package org.c20.echo.feedback;

import java.time.Clock;
import java.time.Instant;
import java.util.UUID;
import org.c20.echo.access.SapGuestSession;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.access.SapInstallation;
import org.c20.echo.access.SapInstallationRepository;
import org.c20.echo.config.SecurityConfiguration;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class SapAbuseReportService implements SapAbuseReporter {
  private final SapEndedSessionRepository endedSessions;
  private final SapAbuseReportRepository reports;
  private final SapGuestSessionRepository guestSessions;
  private final SapInstallationRepository installations;
  private final Clock clock;
  private final TransactionTemplate transactions;

  public SapAbuseReportService(
      SapEndedSessionRepository endedSessions,
      SapAbuseReportRepository reports,
      SapGuestSessionRepository guestSessions,
      SapInstallationRepository installations,
      Clock clock,
      PlatformTransactionManager transactionManager) {
    this.endedSessions = endedSessions;
    this.reports = reports;
    this.guestSessions = guestSessions;
    this.installations = installations;
    this.clock = clock;
    transactions = new TransactionTemplate(transactionManager);
  }

  @Override
  public UUID report(UUID sessionId, AbuseCategory category) {
    if (category != AbuseCategory.SUSPECTED_MISUSE) {
      throw new IllegalArgumentException("The abuse report category is invalid");
    }
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (principal.accountId() == null
        || !"HELPER".equals(principal.role())
        || !"ORDINARY".equals(principal.mode())) {
      throw new AccessDeniedException("Only a registered Helper may report SAP misuse");
    }

    return transactions.execute(
        status -> {
          ReportableSession ended = resolveSession(sessionId);
          if (!principal.accountId().equals(ended.helperId())) {
            throw new AccessDeniedException("Only the assigned Helper may report this session");
          }
          Instant now = clock.instant();
          if (ended.endedAt().isAfter(now)) {
            throw new SessionNotReportableException();
          }
          SapGuestSession guestSession =
              guestSessions
                  .findById(ended.guestSessionId())
                  .orElseThrow(SessionNotReportableException::new);
          if (ended.legacyInstallation() != null
              && !guestSession.getInstallationId().equals(ended.legacyInstallation())) {
            throw new SessionNotReportableException();
          }
          SapInstallation installation =
              installations
                  .findByIdForUpdate(guestSession.getInstallationId())
                  .orElseThrow(SessionNotReportableException::new);
          SapAbuseReport existing = reports.findBySessionId(ended.guestSessionId()).orElse(null);
          if (existing != null) {
            return existing.getId();
          }
          if (ended.legacyInstallation() == null) {
            endedSessions.saveAndFlush(
                new SapEndedSession(
                    ended.guestSessionId(),
                    installation.getId(),
                    principal.accountId(),
                    ended.endedAt()));
          }
          SapAbuseReport report =
              reports.save(
                  new SapAbuseReport(
                      UUID.randomUUID(),
                      ended.guestSessionId(),
                      installation.getId(),
                      principal.accountId(),
                      category.name(),
                      now));
          installation.inhibit(now);
          return report.getId();
        });
  }

  private ReportableSession resolveSession(UUID id) {
    return endedSessions
        .findBySessionId(id)
        .map(
            legacy ->
                new ReportableSession(
                    id,
                    legacy.getAssignedHelperId(),
                    legacy.getEndedAt(),
                    legacy.getInstallationId()))
        .orElseGet(
            () ->
                endedSessions
                    .findCompletedListeningSession(id)
                    .map(
                        session ->
                            new ReportableSession(
                                session.getGuestSessionId(),
                                session.getHelperId(),
                                session.getEndedAt(),
                                null))
                    .orElseThrow(SessionNotReportableException::new));
  }

  private record ReportableSession(
      UUID guestSessionId, UUID helperId, Instant endedAt, UUID legacyInstallation) {}

  public static final class SessionNotReportableException extends RuntimeException {
    public SessionNotReportableException() {
      super("The SAP session is not available for reporting");
    }
  }
}
