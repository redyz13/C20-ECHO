package org.c20.echo.feedback;

import java.time.Clock;
import java.time.Instant;
import java.util.List;
import java.util.OptionalDouble;
import java.util.UUID;
import org.c20.echo.communication.SessionParticipation;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.notifications.NotificationResponse;
import org.c20.echo.notifications.NotificationService;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
class SessionFeedbackService implements FeedbackAffinityProvider {
  private final SessionFeedbackRepository feedback;
  private final SessionParticipation participation;
  private final RequestTransitionService transitions;
  private final NotificationService notifications;
  private final Clock clock;
  private final int threshold;

  SessionFeedbackService(
      SessionFeedbackRepository feedback,
      SessionParticipation participation,
      RequestTransitionService transitions,
      NotificationService notifications,
      Clock clock,
      @Value("${echo.feedback.interruption-threshold:3}") int threshold) {
    if (threshold < 1) throw new IllegalArgumentException("Invalid interruption threshold");
    this.feedback = feedback;
    this.participation = participation;
    this.transitions = transitions;
    this.notifications = notifications;
    this.clock = clock;
    this.threshold = threshold;
  }

  @Transactional
  public FeedbackOutcome submit(UUID sessionId, int rating, Issue issue) {
    var actor = SecurityConfiguration.currentSession();
    if (!"CALLER".equals(actor.role()) || !"ORDINARY".equals(actor.mode())) {
      throw new AccessDeniedException("Registered Caller is required");
    }
    var session = participation.require(sessionId, actor);
    if ("ACTIVE".equals(session.getStatus())) {
      throw new IllegalStateException("Session has not ended");
    }
    transitions.feedbackRecorded(sessionId);
    UUID helper = session.getHelperId();
    if (issue == Issue.NON_AGREED_DISCONNECTION) feedback.lockHelper(helper);
    Instant now = clock.instant();
    feedback.insert(sessionId, actor.accountId(), helper, rating, issue.name(), now);
    if (issue == Issue.NON_AGREED_DISCONNECTION
        && feedback.interruptionCount(helper) == threshold) {
      for (UUID supervisor : feedback.supervisors(helper)) {
        UUID alert = UUID.randomUUID();
        feedback.createAlert(alert, supervisor, helper, threshold, now);
        notifications.deliver(
            supervisor.toString(),
            alert,
            NotificationResponse.Type.SUPERVISOR_ALERT,
            alert.toString());
      }
    }
    return new FeedbackOutcome(session.getRequestId(), "COMPLETED");
  }

  @Override
  @Transactional(readOnly = true)
  public OptionalDouble affinityFor(String callerReference, String helperReference) {
    return feedback.affinity(UUID.fromString(callerReference), UUID.fromString(helperReference));
  }

  @Transactional(readOnly = true)
  public List<SupervisorAlert> alerts() {
    return feedback.alerts(supervisor()).stream()
        .map(
            alert ->
                new SupervisorAlert(
                    alert.id(),
                    "INTERRUPTION_THRESHOLD",
                    alert.open() ? "OPEN" : "ACKNOWLEDGED",
                    alert.createdAt(),
                    alert.helperId(),
                    new ReportSummary(alert.count(), feedback.dates(alert))))
        .toList();
  }

  @Transactional
  public void acknowledge(UUID id) {
    UUID supervisor = supervisor();
    if (!feedback.acknowledge(id, supervisor, clock.instant())) {
      throw new RequestTransitionService.RequestNotFoundException();
    }
    notifications.withdrawEvent(supervisor.toString(), id);
  }

  private static UUID supervisor() {
    var actor = SecurityConfiguration.currentSession();
    if (!"SUPERVISOR".equals(actor.role()) || !"ORDINARY".equals(actor.mode())) {
      throw new AccessDeniedException("Supervisor is required");
    }
    return actor.accountId();
  }

  enum Issue {
    NONE,
    TECHNICAL_PROBLEM,
    NON_AGREED_DISCONNECTION
  }

  record FeedbackOutcome(UUID requestId, String status) {}

  record SupervisorAlert(
      UUID alertId,
      String type,
      String status,
      Instant createdAt,
      UUID helperId,
      ReportSummary reportSummary) {}

  record ReportSummary(int nonAgreedInterruptionCount, List<Instant> reportDates) {}
}
