package org.c20.echo.profiles;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.util.HexFormat;
import java.util.UUID;
import org.c20.echo.access.Account;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.helpers.AvailabilityRepository;
import org.c20.echo.helpers.QualificationRepository;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AccountDeletionService {
  private final AccountRepository accounts;
  private final AuthenticatedSessionRepository sessions;
  private final ProfileRepository profiles;
  private final AvailabilityRepository availability;
  private final QualificationRepository qualifications;
  private final Clock clock;
  private final JdbcTemplate jdbc;
  private final RetentionPolicy retention;

  public AccountDeletionService(
      AccountRepository accounts,
      AuthenticatedSessionRepository sessions,
      ProfileRepository profiles,
      AvailabilityRepository availability,
      QualificationRepository qualifications,
      Clock clock,
      JdbcTemplate jdbc,
      RetentionPolicy retention) {
    this.accounts = accounts;
    this.sessions = sessions;
    this.profiles = profiles;
    this.availability = availability;
    this.qualifications = qualifications;
    this.clock = clock;
    this.jdbc = jdbc;
    this.retention = retention;
  }

  @Transactional
  public void deleteOwn() {
    UUID accountId = ProfileService.requireOwner();
    Account account = accounts.findById(accountId).orElseThrow(ProfileService::notFound);
    var deletionTime = clock.instant();
    sessions.deleteAllByAccountId(accountId);
    jdbc.update(
        "DELETE FROM echo.pending_access WHERE subject_digest = ?", account.getIdentityDigest());
    availability.deleteAllByHelperId(accountId);
    qualifications.deleteAllByHelperId(accountId);
    jdbc.update("DELETE FROM echo.qualification_proposals WHERE helper_id = ?", accountId);
    jdbc.update("DELETE FROM echo.partner_verification_results WHERE helper_id = ?", accountId);
    jdbc.update("DELETE FROM echo.qualification_proposals WHERE proposed_by = ?", accountId);
    jdbc.update(
        "DELETE FROM echo.notifications WHERE recipient_id = ? OR resource_id = ?",
        accountId.toString(),
        accountId.toString());
    profiles
        .findByAccountIdAndDeletedAtIsNull(accountId)
        .ifPresent(profile -> profile.delete(deletionTime));
    jdbc.update(
        "UPDATE echo.session_feedback SET caller_account_id = NULL WHERE caller_account_id = ?",
        accountId);
    jdbc.update(
        "UPDATE echo.listening_requests SET description = NULL WHERE caller_account_id = ?",
        accountId);
    account.anonymize(replacementDigest());
  }

  /** Internal maintenance boundary. Only explicitly configured categories are purged. */
  @Transactional
  public int purgeExpired() {
    var now = clock.instant();
    int removed = 0;
    var sessionDuration = retention.durationFor("inactive-sessions");
    if (sessionDuration != null) {
      removed +=
          jdbc.update(
              "DELETE FROM echo.authenticated_sessions WHERE "
                  + "(revoked_at IS NOT NULL AND revoked_at <= ?) OR expires_at <= ?",
              java.sql.Timestamp.from(now.minus(sessionDuration)),
              java.sql.Timestamp.from(now.minus(sessionDuration)));
    }
    var auditDuration = retention.durationFor("audit-events");
    if (auditDuration != null) {
      removed +=
          jdbc.update(
              "DELETE FROM echo.audit_events WHERE recorded_at <= ?",
              java.sql.Timestamp.from(now.minus(auditDuration)));
    }
    return removed;
  }

  private static String replacementDigest() {
    try {
      byte[] entropy = UUID.randomUUID().toString().getBytes(StandardCharsets.UTF_8);
      return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(entropy));
    } catch (NoSuchAlgorithmException exception) {
      throw new IllegalStateException("Account anonymization is unavailable");
    }
  }
}
