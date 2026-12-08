package org.c20.echo.communication;

import java.security.SecureRandom;
import java.time.Clock;
import java.util.List;
import java.util.UUID;
import org.c20.echo.communication.SessionStateEventPublisher.SessionStateEvent;
import org.c20.echo.requests.ListeningRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class SessionInitiationService {
  private static final List<String> NICKNAMES =
      List.of(
          "Betulla",
          "Papavero",
          "Ginestra",
          "Corallo",
          "Stella",
          "Rugiada",
          "Mimosa",
          "Smeraldo",
          "Nuvola",
          "Cedro",
          "Dalia",
          "Loto");

  private final ListeningSessionRepository sessions;
  private final SessionStateEventPublisher events;
  private final Clock clock;
  private final SecureRandom random;

  public SessionInitiationService(
      ListeningSessionRepository sessions, SessionStateEventPublisher events, Clock clock) {
    this.sessions = sessions;
    this.events = events;
    this.clock = clock;
    this.random = new SecureRandom();
  }

  @Transactional
  public ListeningSessionContext initiate(ListeningRequest request, UUID helperId) {
    if (request == null || helperId == null || !"WAITING".equals(request.getStatus())) {
      throw new IllegalStateException("A waiting request is required for session initiation");
    }
    int callerName = random.nextInt(NICKNAMES.size());
    int helperName = random.nextInt(NICKNAMES.size() - 1);
    if (helperName >= callerName) {
      helperName++;
    }
    ListeningSessionContext session =
        sessions.save(
        new ListeningSessionContext(
            UUID.randomUUID(),
            request.getId(),
            request.getCallerReference(),
            helperId,
            NICKNAMES.get(callerName),
            NICKNAMES.get(helperName),
            request.isCallerMinor(),
            request.getDesiredChannel(),
            clock.instant()));
    events.publish(
        new SessionStateEvent(
            session.getId(), null, SessionStateEventPublisher.State.ACTIVE, session.getStartedAt()));
    return session;
  }
}
