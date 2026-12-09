package org.c20.echo.communication;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.time.Instant;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.escalation.EscalationService;
import org.c20.echo.requests.ListeningRequest;
import org.c20.echo.requests.ListeningRequestRepository;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/sessions")
public class SessionController {
  private final RequestTransitionService transitions;
  private final ListeningRequestRepository requests;
  private final SessionParticipation participation;
  private final TurnCredentialService turn;
  private final EscalationService escalation;

  public SessionController(
      RequestTransitionService transitions,
      ListeningRequestRepository requests,
      SessionParticipation participation,
      TurnCredentialService turn,
      EscalationService escalation) {
    this.transitions = transitions;
    this.requests = requests;
    this.participation = participation;
    this.turn = turn;
    this.escalation = escalation;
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
        ordinaryCaller && "AWAITING_FEEDBACK".equals(request.getStatus()) ? Boolean.TRUE : null,
        caller ? null : "SAP_GUEST".equals(request.getCallerMode()),
        session.isEscalationActive() ? Boolean.FALSE : null,
        caller ? null : escalation.helperView(sessionId));
  }

  @DeleteMapping("/{sessionId}")
  public ResponseEntity<Void> terminate(@PathVariable UUID sessionId) {
    requireParticipant(sessionId);
    transitions.sessionEnded(sessionId);
    return ResponseEntity.noContent().build();
  }

  @PostMapping("/{sessionId}/turn-credentials")
  public ResponseEntity<TurnCredentialService.Credentials> turnCredentials(
      @PathVariable UUID sessionId) {
    var principal = SecurityConfiguration.currentSession();
    var session = participation.require(sessionId, principal);
    if (!"ACTIVE".equals(session.getStatus())) {
      throw new RequestTransitionService.RequestNotFoundException();
    }
    return ResponseEntity.status(HttpStatus.CREATED)
        .cacheControl(CacheControl.noStore())
        .body(turn.issue(sessionId, SessionParticipation.side(session, principal).name()));
  }

  private ListeningSessionContext requireParticipant(UUID sessionId) {
    return participation.require(sessionId, SecurityConfiguration.currentSession());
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
      Boolean feedbackRequired,
      Boolean sapSession,
      Boolean closureAllowed,
      EscalationService.Summary escalationStatus) {}
}
