package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.PendingAccessRepository;
import org.c20.echo.access.VerifiedIdentityService;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;

class AccessSessionLifecycleTest {
  private final Clock clock = Clock.fixed(Instant.parse("2026-12-01T12:00:00Z"), ZoneOffset.UTC);
  private AuthenticatedSessionRepository sessions;
  private AccessService service;

  @BeforeEach
  void setUp() {
    sessions = mock(AuthenticatedSessionRepository.class);
    PlatformTransactionManager transactionManager = mock(PlatformTransactionManager.class);
    when(transactionManager.getTransaction(any())).thenReturn(mock(TransactionStatus.class));

    @SuppressWarnings("unchecked")
    ObjectProvider<AuthenticatedEncryptionService> encryption = mock(ObjectProvider.class);
    service =
        new AccessService(
            mock(AccountRepository.class),
            sessions,
            mock(PendingAccessRepository.class),
            mock(VerifiedIdentityService.class),
            encryption,
            clock,
            transactionManager);
  }

  @Test
  @DisplayName("IV_5_68cc54d991934d2a - RF_GA_5 logout revokes and rejects session")
  void logoutRevokesActiveSession() {
    UUID accountId = UUID.randomUUID();
    UUID sessionId = UUID.randomUUID();
    AuthenticatedSession session =
        new AuthenticatedSession(
            sessionId,
            accountId,
            "token-digest",
            "csrf-token",
            "CALLER",
            "ADULT",
            "ORDINARY",
            clock.instant().minusSeconds(60),
            clock.instant().plusSeconds(3600));
    when(sessions.findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant()))
        .thenReturn(Optional.of(session));
    when(sessions.findByIdAndRevokedAtIsNullAndExpiresAtAfter(
            sessionId, clock.instant().plusSeconds(1)))
        .thenReturn(Optional.empty());

    service.logout(sessionId, accountId);

    assertEquals(clock.instant(), session.getRevokedAt());
    assertThrows(AccessDeniedException.class, () -> service.session(sessionId));
  }

  @Test
  @DisplayName("IV_5_68cc54d991934d2a - RF_GA_5 expired session is rejected")
  void expiredSessionRejected() {
    UUID sessionId = UUID.randomUUID();
    when(sessions.findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant()))
        .thenReturn(Optional.empty());

    assertThrows(AccessDeniedException.class, () -> service.session(sessionId));
  }
}
