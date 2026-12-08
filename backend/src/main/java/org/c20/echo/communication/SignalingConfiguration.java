package org.c20.echo.communication;

import java.util.Map;
import java.util.UUID;
import org.c20.echo.config.ClientOrigins;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.http.server.ServerHttpRequest;
import org.springframework.http.server.ServerHttpResponse;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.socket.WebSocketHandler;
import org.springframework.web.socket.config.annotation.EnableWebSocket;
import org.springframework.web.socket.config.annotation.WebSocketConfigurer;
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry;
import org.springframework.web.socket.server.HandshakeInterceptor;
import org.springframework.web.util.UriComponentsBuilder;

@Configuration(proxyBeanMethods = false)
@EnableWebSocket
public class SignalingConfiguration implements WebSocketConfigurer {
  public static final String PATH = "/ws/signaling";

  private final ClientOrigins origins;
  private final SessionParticipation participation;
  private final SessionSignalingHandler signaling;

  public SignalingConfiguration(
      ClientOrigins origins,
      SessionParticipation participation,
      SessionSignalingHandler signaling) {
    this.origins = origins;
    this.participation = participation;
    this.signaling = signaling;
  }

  @Override
  public void registerWebSocketHandlers(WebSocketHandlerRegistry registry) {
    registry
        .addHandler(signaling, PATH)
        .setAllowedOrigins(origins.allowedOrigins().toArray(String[]::new))
        .addInterceptors(new ParticipantHandshake());
  }

  private class ParticipantHandshake implements HandshakeInterceptor {
    @Override
    public boolean beforeHandshake(
        ServerHttpRequest request,
        ServerHttpResponse response,
        WebSocketHandler handler,
        Map<String, Object> attributes) {
      try {
        // Browsers authenticate with the session cookie and a validated Origin.
        // Native clients without an Origin must use a bearer header.
        if (request.getHeaders().getOrigin() == null
            && request.getHeaders().getFirst("Authorization") == null) {
          throw new AccessDeniedException("An authenticated origin is required");
        }
        String id =
            UriComponentsBuilder.fromUri(request.getURI())
                .build()
                .getQueryParams()
                .getFirst("sessionId");
        UUID sessionId = UUID.fromString(id == null ? "" : id);
        var principal = SecurityConfiguration.currentSession();
        var session = participation.require(sessionId, principal);
        if (!"ACTIVE".equals(session.getStatus())) {
          throw new AccessDeniedException("Session is no longer active");
        }
        attributes.put(
            "participant",
            new SessionSignalingHandler.Participant(
                sessionId, SessionParticipation.side(session, principal), principal));
        return true;
      } catch (IllegalArgumentException
          | AccessDeniedException
          | RequestTransitionService.RequestNotFoundException rejected) {
        response.setStatusCode(HttpStatus.FORBIDDEN);
        return false;
      }
    }

    @Override
    public void afterHandshake(
        ServerHttpRequest request,
        ServerHttpResponse response,
        WebSocketHandler handler,
        Exception exception) {}
  }
}
