package org.c20.echo.requests;

import java.time.Clock;
import java.time.Instant;
import java.util.UUID;
import org.c20.echo.communication.ListeningSessionContext;
import org.c20.echo.communication.ListeningSessionRepository;
import org.c20.echo.communication.SessionStateEventPublisher;
import org.c20.echo.communication.SessionStateEventPublisher.SessionStateEvent;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class RequestTransitionService {
  private final ListeningRequestRepository requests;
  private final ListeningSessionRepository sessions;
  private final SessionStateEventPublisher events;
  private final Clock clock;

  public RequestTransitionService(
      ListeningRequestRepository requests,
      ListeningSessionRepository sessions,
      SessionStateEventPublisher events,
      Clock clock) {
    this.requests = requests;
    this.sessions = sessions;
    this.events = events;
    this.clock = clock;
  }

  @Transactional
  public void helperAccepted(UUID requestId, UUID helperId, UUID sessionId, Instant at) {
    ListeningRequest request = lockRequest(requestId);
    request.assign(helperId, sessionId, at);
  }

  @Transactional
  public void cancel(UUID requestId, Instant at) {
    ListeningRequest request = lockRequest(requestId);
    if ("CANCELLED".equals(request.getStatus())) {
      return;
    }
    if ("IN_PROGRESS".equals(request.getStatus())) {
      request.cancelInDecisionTick(at);
      return;
    }
    request.cancel(at);
  }

  @Transactional
  public void markUnassigned(UUID requestId, Instant at) {
    ListeningRequest request = lockRequest(requestId);
    if ("UNASSIGNED".equals(request.getStatus())) {
      return;
    }
    request.unassign(at);
  }

  @Transactional
  public void sessionEnded(UUID sessionId) {
    ListeningSessionContext initial = findSession(sessionId);
    ListeningRequest request = lockRequest(initial.getRequestId());
    ListeningSessionContext session =
        sessions.findForUpdate(sessionId).orElseThrow(RequestNotFoundException::new);
    if (!session.getRequestId().equals(request.getId())) {
      throw new RequestNotFoundException();
    }
    Instant now = clock.instant();
    SessionStateEventPublisher.State previous =
        SessionStateEventPublisher.State.valueOf(session.getStatus());
    session.terminate(now);
    request.awaitFeedback(now);
    events.publish(
        new SessionStateEvent(
            session.getId(), previous, SessionStateEventPublisher.State.TERMINATED, now));
  }

  @Transactional
  public void sessionInterrupted(UUID sessionId) {
    ListeningSessionContext initial = findSession(sessionId);
    ListeningRequest request = lockRequest(initial.getRequestId());
    ListeningSessionContext session =
        sessions.findForUpdate(sessionId).orElseThrow(RequestNotFoundException::new);
    Instant now = clock.instant();
    SessionStateEventPublisher.State previous =
        SessionStateEventPublisher.State.valueOf(session.getStatus());
    session.interrupt(now);
    request.awaitFeedback(now);
    events.publish(
        new SessionStateEvent(
            session.getId(), previous, SessionStateEventPublisher.State.INTERRUPTED, now));
  }

  @Transactional
  public void feedbackRecorded(UUID sessionId) {
    ListeningSessionContext initial = findSession(sessionId);
    ListeningRequest request = lockRequest(initial.getRequestId());
    if (!"ORDINARY".equals(request.getCallerMode())) {
      throw new IllegalStateException("Safe Access Path sessions do not require feedback");
    }
    request.completeFeedback(clock.instant());
  }

  @Transactional
  public void escalationStarted(UUID sessionId) {
    ListeningSessionContext session = lockSessionAndRequest(sessionId);
    session.activateEscalation();
  }

  @Transactional
  public void escalationResolved(UUID sessionId) {
    ListeningSessionContext session = lockSessionAndRequest(sessionId);
    session.resolveEscalation();
  }

  @Transactional(readOnly = true)
  public ListeningSessionContext session(UUID sessionId) {
    return findSession(sessionId);
  }

  private ListeningSessionContext lockSessionAndRequest(UUID sessionId) {
    ListeningSessionContext initial = findSession(sessionId);
    lockRequest(initial.getRequestId());
    return sessions.findForUpdate(sessionId).orElseThrow(RequestNotFoundException::new);
  }

  private ListeningSessionContext findSession(UUID sessionId) {
    if (sessionId == null) {
      throw new RequestNotFoundException();
    }
    return sessions.findById(sessionId).orElseThrow(RequestNotFoundException::new);
  }

  private ListeningRequest lockRequest(UUID requestId) {
    if (requestId == null) {
      throw new RequestNotFoundException();
    }
    return requests.findForUpdate(requestId).orElseThrow(RequestNotFoundException::new);
  }

  public static final class RequestNotFoundException extends RuntimeException {}
}
