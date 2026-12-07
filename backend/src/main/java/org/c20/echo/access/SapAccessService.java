package org.c20.echo.access;

import java.security.SecureRandom;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.UUID;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class SapAccessService {
  private static final Duration SESSION_LIFETIME = Duration.ofHours(8);
  private static final SecureRandom RANDOM = new SecureRandom();

  private final SapInstallationRepository installations;
  private final SapAdmissionRepository admissions;
  private final SapGuestSessionRepository sessions;
  private final SapDevicePolicy policy;
  private final Clock clock;
  private final TransactionTemplate transactions;

  public SapAccessService(
      SapInstallationRepository installations,
      SapAdmissionRepository admissions,
      SapGuestSessionRepository sessions,
      SapDevicePolicy policy,
      Clock clock,
      PlatformTransactionManager transactionManager) {
    this.installations = installations;
    this.admissions = admissions;
    this.sessions = sessions;
    this.policy = policy;
    this.clock = clock;
    transactions = new TransactionTemplate(transactionManager);
  }

  /** Establish the protected installation binding without creating a session or consuming quota. */
  public String prepareInstallation(String installationCredential) {
    validateInstallationCredential(installationCredential);
    return transactions.execute(
        status -> {
          if (installationCredential != null) {
            installations
                .findByCredentialDigestForUpdate(AccessService.digest(installationCredential))
                .orElseThrow(InvalidInstallationCredentialException::new);
            return null;
          }
          String credential = randomValue();
          installations.saveAndFlush(
              new SapInstallation(
                  UUID.randomUUID(), AccessService.digest(credential), clock.instant()));
          return credential;
        });
  }

  private static void validateInstallationCredential(String credential) {
    if (credential != null && !credential.matches("[A-Za-z0-9_-]{43}")) {
      throw new InvalidInstallationCredentialException();
    }
  }

  public AdmissionResult admit(
      String declaredAgeCategory,
      boolean parentInvolvementProblematic,
      boolean consentAccepted,
      String consentVersion,
      UUID idempotencyKey,
      String installationCredential) {
    if (!"AGE_14_TO_17".equals(declaredAgeCategory)
        || !parentInvolvementProblematic
        || !consentAccepted
        || !AccessService.NOTICE_VERSION.equals(consentVersion)) {
      throw new AdmissionDeniedException();
    }
    if (idempotencyKey == null) {
      throw new IllegalArgumentException("An admission idempotency key is required");
    }
    validateInstallationCredential(installationCredential);

    return transactions.execute(
        status -> {
          String idempotencyDigest = AccessService.digest(idempotencyKey.toString());
          admissions.lockAttempt(idempotencyDigest);
          Instant now = clock.instant();
          String issuedInstallationCredential = null;
          SapInstallation installation;
          if (installationCredential == null) {
            // Legacy single-request clients must fail closed if the initial credential was lost.
            if (admissions.existsByIdempotencyKeyDigest(idempotencyDigest)) {
              throw new AdmissionBindingConflictException();
            }
            issuedInstallationCredential = randomValue();
            installation =
                installations.saveAndFlush(
                    new SapInstallation(
                        UUID.randomUUID(),
                        AccessService.digest(issuedInstallationCredential),
                        now));
          } else {
            installation =
                installations
                    .findByCredentialDigestForUpdate(AccessService.digest(installationCredential))
                    .orElseThrow(InvalidInstallationCredentialException::new);
          }

          if (installation.getInhibitedAt() != null) {
            throw new AdmissionDeniedException();
          }

          SapAdmission previous =
              admissions
                  .findByInstallationIdAndIdempotencyKeyDigest(
                      installation.getId(), idempotencyDigest)
                  .orElse(null);
          if (previous != null) {
            SapGuestSession session =
                sessions
                    .findByIdAndRevokedAtIsNullAndExpiresAtAfter(previous.getSessionId(), now)
                    .orElseThrow(AdmissionConflictException::new);
            String sessionToken = randomValue();
            String csrfToken = randomValue();
            session.rotateCredential(AccessService.digest(sessionToken), csrfToken);
            return new AdmissionResult(
                previous.getId(),
                accessSession(session),
                sessionToken,
                csrfToken,
                issuedInstallationCredential);
          }

          // A key is never proof of possession of an installation, even after storage loss.
          if (admissions.existsByIdempotencyKeyDigest(idempotencyDigest)) {
            throw new AdmissionBindingConflictException();
          }
          long recentAdmissions =
              admissions.countByInstallationIdAndAdmittedAtAfter(
                  installation.getId(), policy.windowStart(now));
          if (recentAdmissions >= policy.maximumAdmissions()) {
            throw new QuotaExceededException();
          }

          String sessionToken = randomValue();
          String csrfToken = randomValue();
          UUID sessionId = UUID.randomUUID();
          SapGuestSession session =
              sessions.save(
                  new SapGuestSession(
                      sessionId,
                      installation.getId(),
                      AccessService.digest(sessionToken),
                      csrfToken,
                      now,
                      now.plus(SESSION_LIFETIME)));
          SapAdmission admission =
              admissions.save(
                  new SapAdmission(
                      UUID.randomUUID(), installation.getId(), idempotencyDigest, sessionId, now));
          return new AdmissionResult(
              admission.getId(),
              accessSession(session),
              sessionToken,
              csrfToken,
              issuedInstallationCredential);
        });
  }

  public AccessService.AccessSession session(UUID sessionId) {
    SapGuestSession session = activeSession(sessionId);
    return accessSession(session);
  }

  public String csrfToken(UUID sessionId) {
    return activeSession(sessionId).getCsrfToken();
  }

  public void logout(UUID sessionId) {
    transactions.executeWithoutResult(
        status -> {
          SapGuestSession session =
              sessions
                  .findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant())
                  .orElse(null);
          if (session != null) {
            session.revoke(clock.instant());
          }
        });
  }

  private SapGuestSession activeSession(UUID sessionId) {
    return sessions
        .findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant())
        .orElseThrow(() -> new AccessDeniedException("An active SAP guest session is required"));
  }

  private static AccessService.AccessSession accessSession(SapGuestSession session) {
    return new AccessService.AccessSession(
        session.getId(), "CALLER", true, "SAP_GUEST", session.getExpiresAt(), "MINOR");
  }

  private static String randomValue() {
    byte[] value = new byte[32];
    RANDOM.nextBytes(value);
    return Base64.getUrlEncoder().withoutPadding().encodeToString(value);
  }

  public record AdmissionResult(
      UUID admissionId,
      AccessService.AccessSession session,
      String sessionToken,
      String csrfToken,
      String installationCredential) {}

  public static final class AdmissionDeniedException extends RuntimeException {
    public AdmissionDeniedException() {
      super("Safe Access Path admission is not available");
    }
  }

  public static final class InvalidInstallationCredentialException extends RuntimeException {
    public InvalidInstallationCredentialException() {
      super("The installation credential is invalid");
    }
  }

  public static final class QuotaExceededException extends RuntimeException {
    public QuotaExceededException() {
      super("The Safe Access Path usage limit has been reached");
    }
  }

  public static final class AdmissionBindingConflictException extends RuntimeException {
    public AdmissionBindingConflictException() {
      super("The admission attempt belongs to an unavailable installation binding");
    }
  }

  public static final class AdmissionConflictException extends RuntimeException {
    public AdmissionConflictException() {
      super("The admission has already ended");
    }
  }
}
