package org.c20.echo.communication;

import java.time.Clock;
import java.util.UUID;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.config.SecurityConfiguration.SessionPrincipal;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;

@Service
public class SessionParticipation {
  private final RequestTransitionService transitions;
  private final AuthenticatedSessionRepository ordinarySessions;
  private final SapGuestSessionRepository sapSessions;
  private final Clock clock;

  public SessionParticipation(
      RequestTransitionService transitions,
      AuthenticatedSessionRepository ordinarySessions,
      SapGuestSessionRepository sapSessions,
      Clock clock) {
    this.transitions = transitions;
    this.ordinarySessions = ordinarySessions;
    this.sapSessions = sapSessions;
    this.clock = clock;
  }

  public ListeningSessionContext require(UUID id, SessionPrincipal principal) {
    ListeningSessionContext session = transitions.session(id);
    if (side(session, principal) == null) {
      throw new AccessDeniedException("Session participant is required");
    }
    return session;
  }

  public boolean isSignedIn(SessionPrincipal principal) {
    if ("SAP_GUEST".equals(principal.mode())) {
      return sapSessions
          .findByIdAndRevokedAtIsNullAndExpiresAtAfter(principal.sessionId(), clock.instant())
          .isPresent();
    }
    return ordinarySessions
        .findByIdAndRevokedAtIsNullAndExpiresAtAfter(principal.sessionId(), clock.instant())
        .filter(session -> session.getAccountId().equals(principal.accountId()))
        .isPresent();
  }

  static Side side(ListeningSessionContext session, SessionPrincipal principal) {
    if ("CALLER".equals(principal.role())
        && session.getCallerReference().equals(principal.getName())
        && ("ORDINARY".equals(principal.mode()) || "SAP_GUEST".equals(principal.mode()))) {
      return Side.CALLER;
    }
    if ("HELPER".equals(principal.role())
        && "ORDINARY".equals(principal.mode())
        && session.getHelperId().equals(principal.accountId())) {
      return Side.HELPER;
    }
    return null;
  }

  enum Side {
    CALLER,
    HELPER;

    Side other() {
      return this == CALLER ? HELPER : CALLER;
    }
  }
}
