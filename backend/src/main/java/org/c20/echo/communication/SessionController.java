package org.c20.echo.communication;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.time.Instant;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.requests.ListeningRequest;
import org.c20.echo.requests.ListeningRequestRepository;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/sessions")
public class SessionController {
  private final RequestTransitionService transitions;
  private final ListeningRequestRepository requests;

  public SessionController(
      RequestTransitionService transitions, ListeningRequestRepository requests) {
    this.transitions = transitions;
    this.requests = requests;
  }

  @GetMapping("/{sessionId}")
  public SessionView get(@PathVariable UUID sessionId) {
    ListeningSessionContext session = requireParticipant(sessionId);
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    ListeningRequest request =
        requests
            .findById(session.getRequestId())
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    boolean caller = session.getCallerReference().equals(principal.getName());
    boolean ordinaryCaller = caller && "ORDINARY".equals(principal.mode());
    return new SessionView(
        session.getId(),
        SessionStateEventPublisher.State.valueOf(session.getStatus()),
        session.getStartedAt(),
        caller ? session.getHelperNickname() : session.getCallerNickname(),
        caller ? null : session.isCallerMinor(),
        session.getRequestId(),
        session.getDesiredChannel(),
        ordinaryCaller && "AWAITING_FEEDBACK".equals(request.getStatus())
            ? Boolean.TRUE
            : null);
  }

  @DeleteMapping("/{sessionId}")
  public ResponseEntity<Void> terminate(@PathVariable UUID sessionId) {
    requireParticipant(sessionId);
    transitions.sessionEnded(sessionId);
    return ResponseEntity.noContent().build();
  }

  private ListeningSessionContext requireParticipant(UUID sessionId) {
    ListeningSessionContext session =
        transitions
            .session(sessionId);
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    boolean caller =
        "CALLER".equals(principal.role())
            && session.getCallerReference().equals(principal.getName())
            && ("ORDINARY".equals(principal.mode()) || "SAP_GUEST".equals(principal.mode()));
    boolean helper =
        "HELPER".equals(principal.role())
            && "ORDINARY".equals(principal.mode())
            && principal.accountId() != null
            && principal.accountId().equals(session.getHelperId());
    if (!caller && !helper) {
      throw new AccessDeniedException("Session participant is required");
    }
    return session;
  }

  @JsonInclude(JsonInclude.Include.NON_NULL)
  public record SessionView(
      UUID sessionId,
      SessionStateEventPublisher.State status,
      Instant startedAt,
      String peerNickname,
      Boolean callerIsMinor,
      UUID requestId,
      String channel,
      Boolean feedbackRequired) {}
}
