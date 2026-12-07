package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.SapAccessService;
import org.c20.echo.access.SapAdmission;
import org.c20.echo.access.SapAdmissionRepository;
import org.c20.echo.access.SapDevicePolicy;
import org.c20.echo.access.SapGuestSession;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.access.SapInstallation;
import org.c20.echo.access.SapInstallationRepository;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.feedback.SapAbuseReport;
import org.c20.echo.feedback.SapAbuseReportRepository;
import org.c20.echo.feedback.SapAbuseReportService;
import org.c20.echo.feedback.SapEndedSession;
import org.c20.echo.feedback.SapEndedSessionRepository;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.SimpleTransactionStatus;

@ExtendWith(MockitoExtension.class)
class SapAbuseReportTest {
  private static final Instant NOW = Instant.parse("2026-11-30T12:00:00Z");
  private static final UUID SESSION_ID = UUID.fromString("00000000-0000-4000-8000-000000000101");
  private static final UUID INSTALLATION_ID =
      UUID.fromString("00000000-0000-4000-8000-000000000102");
  private static final UUID HELPER_ID = UUID.fromString("00000000-0000-4000-8000-000000000103");
  private static final String INSTALLATION_CREDENTIAL = "R".repeat(43);

  @Mock private SapEndedSessionRepository endedSessions;
  @Mock private SapAbuseReportRepository reports;
  @Mock private SapGuestSessionRepository guestSessions;
  @Mock private SapInstallationRepository installations;
  @Mock private SapAdmissionRepository admissions;

  private SapInstallation installation;
  private SapAbuseReportService reporter;

  @BeforeEach
  void setUp() {
    installation = new SapInstallation(INSTALLATION_ID, "synthetic-credential-digest", NOW);
    reporter =
        new SapAbuseReportService(
            endedSessions,
            reports,
            guestSessions,
            installations,
            Clock.fixed(NOW, ZoneOffset.UTC),
            new NoOpTransactionManager());

    when(endedSessions.findBySessionId(SESSION_ID))
        .thenReturn(
            Optional.of(
                new SapEndedSession(SESSION_ID, INSTALLATION_ID, HELPER_ID, NOW.minusSeconds(30))));
    when(guestSessions.findById(SESSION_ID))
        .thenReturn(
            Optional.of(
                new SapGuestSession(
                    SESSION_ID,
                    INSTALLATION_ID,
                    "synthetic-session-digest",
                    "synthetic-csrf-token",
                    NOW.minus(Duration.ofHours(1)),
                    NOW.plus(Duration.ofHours(1)))));
    when(installations.findByIdForUpdate(INSTALLATION_ID)).thenReturn(Optional.of(installation));
    when(reports.findBySessionId(SESSION_ID)).thenReturn(Optional.empty());
    when(reports.save(any(SapAbuseReport.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));
  }

  @AfterEach
  void clearSecurityContext() {
    SecurityContextHolder.clearContext();
  }

  @Test
  @DisplayName("RF_GA_8: assigned Helper report permanently restricts SAP on that installation")
  void reportInhibitsInstallationAndBlocksNextAdmission() {
    SecurityConfiguration.SessionPrincipal principal =
        new SecurityConfiguration.SessionPrincipal(
            HELPER_ID, UUID.randomUUID(), "HELPER", "ORDINARY");
    SecurityContextHolder.getContext()
        .setAuthentication(
            new UsernamePasswordAuthenticationToken(
                principal, null, List.of(new SimpleGrantedAuthority("ROLE_HELPER"))));

    UUID reportId =
        reporter.report(SESSION_ID, SapAbuseReportService.AbuseCategory.SUSPECTED_MISUSE);

    assertEquals(NOW, installation.getInhibitedAt());
    ArgumentCaptor<SapAbuseReport> reportCaptor = ArgumentCaptor.forClass(SapAbuseReport.class);
    verify(reports).save(reportCaptor.capture());
    assertEquals(reportId, reportCaptor.getValue().getId());
    assertEquals(SESSION_ID, reportCaptor.getValue().getSessionId());
    assertEquals(INSTALLATION_ID, reportCaptor.getValue().getInstallationId());
    assertEquals(HELPER_ID, reportCaptor.getValue().getReporterId());
    assertEquals("SUSPECTED_MISUSE", reportCaptor.getValue().getCategory());
    assertEquals(NOW, reportCaptor.getValue().getReportedAt());

    when(installations.findByCredentialDigestForUpdate(anyString()))
        .thenReturn(Optional.of(installation));
    SapAccessService sapAccess =
        new SapAccessService(
            installations,
            admissions,
            guestSessions,
            new SapDevicePolicy(3, Duration.ofHours(24)),
            Clock.fixed(NOW, ZoneOffset.UTC),
            new NoOpTransactionManager());

    assertThrows(
        SapAccessService.AdmissionDeniedException.class,
        () ->
            sapAccess.admit(
                "AGE_14_TO_17",
                true,
                true,
                AccessService.NOTICE_VERSION,
                UUID.randomUUID(),
                INSTALLATION_CREDENTIAL));

    verify(admissions, never()).save(any(SapAdmission.class));
    verify(guestSessions, never()).save(any(SapGuestSession.class));
  }

  private static final class NoOpTransactionManager implements PlatformTransactionManager {
    @Override
    public TransactionStatus getTransaction(TransactionDefinition definition) {
      return new SimpleTransactionStatus();
    }

    @Override
    public void commit(TransactionStatus status) {}

    @Override
    public void rollback(TransactionStatus status) {}
  }
}
