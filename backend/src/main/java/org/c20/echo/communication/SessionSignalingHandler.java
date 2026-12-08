package org.c20.echo.communication;

import java.io.IOException;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.EnumMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import org.c20.echo.communication.SessionParticipation.Side;
import org.c20.echo.config.SecurityConfiguration.SessionPrincipal;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.event.EventListener;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.TextMessage;
import org.springframework.web.socket.WebSocketSession;
import org.springframework.web.socket.handler.ConcurrentWebSocketSessionDecorator;
import org.springframework.web.socket.handler.TextWebSocketHandler;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Component
class SessionSignalingHandler extends TextWebSocketHandler {
  private static final int FRAME_LIMIT = 16_384;
  private final Map<UUID, Room> rooms = new ConcurrentHashMap<>();
  private final JsonMapper json = JsonMapper.builder().build();
  private final SessionParticipation participation;
  private final RequestTransitionService transitions;
  private final Clock clock;
  private final Duration grace;

  SessionSignalingHandler(
      SessionParticipation participation,
      RequestTransitionService transitions,
      Clock clock,
      @Value("${echo.communication.disconnect-grace:PT20S}") Duration grace) {
    if (grace.isNegative() || grace.isZero()) {
      throw new IllegalArgumentException("Invalid communication grace period");
    }
    this.participation = participation;
    this.transitions = transitions;
    this.clock = clock;
    this.grace = grace;
  }

  record Participant(UUID sessionId, Side side, SessionPrincipal principal) {}

  private record Connection(WebSocketSession socket, Participant participant) {}

  private static final class Room {
    private final Map<Side, Connection> sockets = new EnumMap<>(Side.class);
    private final Map<Side, Boolean> connected = new EnumMap<>(Side.class);
    private Instant expiresAt;
  }

  @Override
  public void afterConnectionEstablished(WebSocketSession socket) throws IOException {
    Participant participant = participant(socket);
    if (!participation.isSignedIn(participant.principal())) {
      socket.close(CloseStatus.POLICY_VIOLATION);
      return;
    }
    socket.setTextMessageSizeLimit(FRAME_LIMIT);
    Room room = rooms.computeIfAbsent(participant.sessionId(), id -> new Room());
    Connection previous;
    synchronized (room) {
      if (rooms.get(participant.sessionId()) != room) {
        socket.close(CloseStatus.NORMAL);
        return;
      }
      previous =
          room.sockets.put(
              participant.side(),
              new Connection(
                  new ConcurrentWebSocketSessionDecorator(socket, 2_000, 32_768), participant));
      room.connected.clear();
      if (room.sockets.size() == 2) {
        if (previous != null) startDeadline(room);
        emit(room, Side.CALLER, "ready");
        emit(room, Side.HELPER, "ready");
      } else {
        emit(room, participant.side(), "waiting");
      }
    }
    if (previous != null) close(previous, CloseStatus.NORMAL);
  }

  @Override
  protected void handleTextMessage(WebSocketSession socket, TextMessage message)
      throws IOException {
    Participant participant = participant(socket);
    Room room = rooms.get(participant.sessionId());
    if (room == null || !participation.isSignedIn(participant.principal())) {
      socket.close(CloseStatus.POLICY_VIOLATION);
      return;
    }
    JsonNode frame;
    try {
      frame = json.readTree(message.getPayload());
    } catch (JacksonException invalid) {
      socket.close(CloseStatus.BAD_DATA);
      return;
    }
    if (frame == null || !frame.isObject()) {
      socket.close(CloseStatus.BAD_DATA);
      return;
    }
    synchronized (room) {
      Connection source = room.sockets.get(participant.side());
      if (source == null || !source.socket().getId().equals(socket.getId())) return;
      String type = frame.path("type").asString();
      if ("ping".equals(type) && frame.size() == 1) {
        emit(room, participant.side(), "pong");
      } else if ("connected".equals(type) && frame.size() == 1) {
        room.connected.put(participant.side(), true);
        if (room.connected.size() == 2) room.expiresAt = null;
      } else if ("disconnected".equals(type) && frame.size() == 1) {
        room.connected.remove(participant.side());
        startDeadline(room);
        emit(room, participant.side().other(), "peer-disconnected");
      } else if (isSignal(frame, type, participant.side())) {
        Connection peer = room.sockets.get(participant.side().other());
        if (peer != null) send(peer, message);
      } else {
        socket.close(CloseStatus.BAD_DATA);
      }
    }
  }

  private static boolean isSignal(JsonNode frame, String type, Side side) {
    if (("offer".equals(type) && side == Side.CALLER)
        || ("answer".equals(type) && side == Side.HELPER)) {
      JsonNode sdp = frame.path("sdp");
      return frame.size() == 2
          && sdp.isString()
          && sdp.asString().startsWith("v=0")
          && sdp.asString()
              .lines()
              .filter(line -> line.startsWith("a=candidate:"))
              .allMatch(line -> line.contains(" typ relay"));
    }
    if (!"ice".equals(type) || frame.size() != 4) return false;
    JsonNode candidate = frame.path("candidate");
    JsonNode mid = frame.path("sdpMid");
    JsonNode index = frame.path("sdpMLineIndex");
    return candidate.isString()
        && candidate.asString().startsWith("candidate:")
        && candidate.asString().length() < 1024
        && candidate.asString().contains(" typ relay")
        && (mid.isNull() || (mid.isString() && mid.asString().length() < 32))
        && (index.isNull()
            || (index.isIntegralNumber() && index.asInt() >= 0 && index.asInt() < 4));
  }

  @Override
  public void afterConnectionClosed(WebSocketSession socket, CloseStatus status) {
    Participant participant = participant(socket);
    Room room = rooms.get(participant.sessionId());
    if (room == null) return;
    synchronized (room) {
      Connection current = room.sockets.get(participant.side());
      if (current != null && current.socket().getId().equals(socket.getId())) {
        room.sockets.remove(participant.side());
        room.connected.remove(participant.side());
        startDeadline(room);
        emit(room, participant.side().other(), "peer-disconnected");
      }
    }
  }

  private void startDeadline(Room room) {
    if (room.expiresAt == null) room.expiresAt = clock.instant().plus(grace);
  }

  @Scheduled(fixedDelay = 1000)
  void reapConnections() {
    rooms.forEach(
        (id, room) -> {
          boolean expired;
          synchronized (room) {
            for (Connection connection : room.sockets.values().toArray(Connection[]::new)) {
              if (!participation.isSignedIn(connection.participant().principal())) {
                close(connection, CloseStatus.POLICY_VIOLATION);
              }
            }
            expired = room.expiresAt != null && !clock.instant().isBefore(room.expiresAt);
          }
          if (!expired) return;
          try {
            var session = transitions.session(id);
            if (!"ACTIVE".equals(session.getStatus())) {
              closeRoom(id);
            } else if (!session.isEscalationActive()) {
              synchronized (room) {
                if (room.expiresAt != null && !clock.instant().isBefore(room.expiresAt)) {
                  transitions.sessionInterrupted(id);
                }
              }
            }
          } catch (RequestTransitionService.RequestNotFoundException missing) {
            closeRoom(id);
          } catch (IllegalStateException raced) {
            // A concurrent termination or escalation changed the state. Recheck on the next tick.
          }
        });
  }

  @EventListener
  void sessionClosed(SessionStateEventPublisher.SessionStateEvent event) {
    closeRoom(event.sessionId());
  }

  private void closeRoom(UUID id) {
    Room room = rooms.remove(id);
    if (room == null) return;
    synchronized (room) {
      for (Connection connection : room.sockets.values()) {
        send(connection, new TextMessage("{\"type\":\"ended\"}"));
        close(connection, CloseStatus.NORMAL);
      }
      room.sockets.clear();
      room.connected.clear();
    }
  }

  private static Participant participant(WebSocketSession socket) {
    return (Participant) socket.getAttributes().get("participant");
  }

  private static void emit(Room room, Side side, String type) {
    Connection connection = room.sockets.get(side);
    if (connection != null) send(connection, new TextMessage("{\"type\":\"" + type + "\"}"));
  }

  private static void send(Connection connection, TextMessage message) {
    try {
      if (connection.socket().isOpen()) connection.socket().sendMessage(message);
    } catch (IOException | IllegalStateException unavailable) {
      close(connection, CloseStatus.SERVER_ERROR);
    }
  }

  private static void close(Connection connection, CloseStatus status) {
    try {
      if (connection.socket().isOpen()) connection.socket().close(status);
    } catch (IOException ignored) {
      // The connection has already failed. No signaling payload is recorded.
    }
  }
}
