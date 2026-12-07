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

  public AccountDeletionService(
      AccountRepository accounts,
      AuthenticatedSessionRepository sessions,
      ProfileRepository profiles,
      AvailabilityRepository availability,
      QualificationRepository qualifications,
      Clock clock,
      JdbcTemplate jdbc) {
    this.accounts = accounts;
    this.sessions = sessions;
    this.profiles = profiles;
    this.availability = availability;
    this.qualifications = qualifications;
    this.clock = clock;
    this.jdbc = jdbc;
  }

  @Transactional
  public void deleteOwn() {
    UUID accountId = ProfileService.requireOwner();
    Account account = accounts.findById(accountId).orElseThrow(ProfileService::notFound);
    var deletionTime = clock.instant();
    sessions
        .findAllByAccountIdAndRevokedAtIsNull(accountId)
        .forEach(session -> session.revoke(deletionTime));
    availability.deleteAllByHelperId(accountId);
    qualifications.deleteAllByHelperId(accountId);
    jdbc.update("DELETE FROM echo.qualification_proposals WHERE helper_id = ?", accountId);
    jdbc.update("DELETE FROM echo.partner_verification_results WHERE helper_id = ?", accountId);
    jdbc.update("DELETE FROM echo.notifications WHERE recipient_id = ?", accountId.toString());
    profiles
        .findByAccountIdAndDeletedAtIsNull(accountId)
        .ifPresent(profile -> profile.delete(deletionTime));
    account.anonymize(replacementDigest());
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
