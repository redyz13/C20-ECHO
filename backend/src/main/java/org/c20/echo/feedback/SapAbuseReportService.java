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
          SapEndedSession ended =
              endedSessions
                  .findBySessionId(sessionId)
                  .orElseThrow(SessionNotReportableException::new);
          if (!principal.accountId().equals(ended.getAssignedHelperId())) {
            throw new AccessDeniedException("Only the assigned Helper may report this session");
          }
          Instant now = clock.instant();
          if (ended.getEndedAt().isAfter(now)) {
            throw new SessionNotReportableException();
          }
          SapGuestSession guestSession =
              guestSessions.findById(sessionId).orElseThrow(SessionNotReportableException::new);
          if (!guestSession.getInstallationId().equals(ended.getInstallationId())) {
            throw new SessionNotReportableException();
          }
          SapInstallation installation =
              installations
                  .findByIdForUpdate(ended.getInstallationId())
                  .orElseThrow(SessionNotReportableException::new);
          SapAbuseReport existing = reports.findBySessionId(sessionId).orElse(null);
          if (existing != null) {
            return existing.getId();
          }
          SapAbuseReport report =
              reports.save(
                  new SapAbuseReport(
                      UUID.randomUUID(),
                      sessionId,
                      installation.getId(),
                      principal.accountId(),
                      category.name(),
                      now));
          installation.inhibit(now);
          return report.getId();
        });
  }

  public static final class SessionNotReportableException extends RuntimeException {
    public SessionNotReportableException() {
      super("The SAP session is not available for reporting");
    }
  }
}
