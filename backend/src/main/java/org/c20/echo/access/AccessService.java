package org.c20.echo.access;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Base64;
import java.util.HexFormat;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class AccessService {
  public static final String NOTICE_VERSION = "echo-access-v1";
  private static final Duration PENDING_LIFETIME = Duration.ofMinutes(10);
  private static final Duration SESSION_LIFETIME = Duration.ofHours(8);
  private static final SecureRandom RANDOM = new SecureRandom();

  private final AccountRepository accounts;
  private final AuthenticatedSessionRepository sessions;
  private final PendingAccessRepository pendingAccesses;
  private final VerifiedIdentityService identities;
  private final AuthenticatedEncryptionService encryption;
  private final Clock clock;
  private final TransactionTemplate transactions;

  public AccessService(
      AccountRepository accounts,
      AuthenticatedSessionRepository sessions,
      PendingAccessRepository pendingAccesses,
      VerifiedIdentityService identities,
      ObjectProvider<AuthenticatedEncryptionService> encryption,
      Clock clock,
      PlatformTransactionManager transactionManager) {
    this.accounts = accounts;
    this.sessions = sessions;
    this.pendingAccesses = pendingAccesses;
    this.identities = identities;
    this.encryption = encryption.getIfAvailable();
    this.clock = clock;
    transactions = new TransactionTemplate(transactionManager);
  }

  public CompletionStage<AccessResult> startOrdinaryAccess(
      String declaredAgeCategory,
      boolean consentAccepted,
      String consentVersion,
      String authenticationMethod) {
    return startOrdinaryAccess(
        declaredAgeCategory, consentAccepted, consentVersion, authenticationMethod, null);
  }

  public CompletionStage<AccessResult> startOrdinaryAccess(
      String declaredAgeCategory,
      boolean consentAccepted,
      String consentVersion,
      String authenticationMethod,
      String partnerCode) {
    return startOrdinaryAccess(
        declaredAgeCategory,
        consentAccepted,
        consentVersion,
        authenticationMethod,
        partnerCode,
        null);
  }

  public boolean supportsDemoIdentities() {
    return identities.supportsDemoIdentities();
  }

  public CompletionStage<AccessResult> startOrdinaryAccess(
      String declaredAgeCategory,
      boolean consentAccepted,
      String consentVersion,
      String authenticationMethod,
      String partnerCode,
      String demoIdentity) {
    if (!consentAccepted
        || !NOTICE_VERSION.equals(consentVersion)
        || !("SPID".equals(authenticationMethod) || "CIE".equals(authenticationMethod))) {
      throw new IllegalArgumentException("The access request is invalid");
    }
    if (!("UNDER_14".equals(declaredAgeCategory)
        || "MINOR".equals(declaredAgeCategory)
        || "ADULT".equals(declaredAgeCategory))) {
      throw new IllegalArgumentException("The declared age category is invalid");
    }
    if ("UNDER_14".equals(declaredAgeCategory)) {
      return CompletableFuture.completedFuture(AccessResult.refused());
    }

    if (demoIdentity != null && !identities.supportsDemoIdentities()) {
      return CompletableFuture.completedFuture(AccessResult.refused());
    }
    var authentication =
        demoIdentity == null ? identities.authenticate() : identities.authenticate(demoIdentity);
    return authentication
        .thenCompose(
            identity -> {
              if (identity == null) {
                return CompletableFuture.completedFuture(AccessResult.refused());
              }
              String verifiedCategory = identity.ageCategory().name();
              if ("UNDER_14".equals(verifiedCategory)
                  || !declaredAgeCategory.equals(verifiedCategory)) {
                return CompletableFuture.completedFuture(AccessResult.refused());
              }
              CompletionStage<Boolean> qualificationCheck =
                  identity.role() == org.c20.echo.integrations.IdentityProvider.Role.CALLER
                      ? identities.verifyQualification(identity.role())
                      : identities.verifyQualification(identity.role(), partnerCode);
              return qualificationCheck.thenCompose(
                  qualified -> {
                    if (!qualified) {
                      return CompletableFuture.completedFuture(AccessResult.refused());
                    }
                    if ("MINOR".equals(verifiedCategory)) {
                      return CompletableFuture.completedFuture(
                          createParentalChallenge(identity, consentVersion));
                    }
                    return CompletableFuture.completedFuture(
                        activate(identity, consentVersion, null, null, partnerCode));
                  });
            })
        .exceptionallyCompose(
            failure -> {
              Throwable cause =
                  failure instanceof java.util.concurrent.CompletionException
                          && failure.getCause() != null
                      ? failure.getCause()
                      : failure;
              if (cause instanceof java.util.concurrent.CancellationException) {
                return CompletableFuture.completedFuture(AccessResult.cancelled());
              }
              return CompletableFuture.failedFuture(cause);
            });
  }

  public CompletionStage<AccessResult> requestParentalAuthorization(
      UUID challengeId, String bindingValue) {
    if (challengeId == null || bindingValue == null || bindingValue.isBlank()) {
      return CompletableFuture.completedFuture(AccessResult.refused());
    }
    PendingAccess pending = consumePending(challengeId, bindingValue);
    if (pending == null) {
      return CompletableFuture.completedFuture(AccessResult.expired());
    }
    return identities
        .verifyParentalAuthorization(pending.getSubjectDigest())
        .handle(
            (authorized, failure) -> {
              if (failure != null) {
                deletePending(pending.getId());
                throw new java.util.concurrent.CompletionException(failure);
              }
              if (!Boolean.TRUE.equals(authorized)) {
                deletePending(pending.getId());
                return AccessResult.refused();
              }
              AccessResult result =
                  activate(
                      pending.getSubjectDigest(),
                      pending.getRole(),
                      pending.getAgeCategory(),
                      pending.identityEnvelope(),
                      pending.consentEnvelope(),
                      null);
              deletePending(pending.getId());
              return result;
            });
  }

  public AccessSession session(UUID sessionId) {
    AuthenticatedSession session =
        sessions
            .findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant())
            .orElseThrow(() -> new AccessDeniedException("An active session is required"));
    return sessionDto(session);
  }

  public String csrfToken(UUID sessionId) {
    AuthenticatedSession session =
        sessions
            .findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant())
            .orElseThrow(() -> new AccessDeniedException("An active session is required"));
    return session.getCsrfToken();
  }

  public void logout(UUID sessionId, UUID accountId) {
    transactions.executeWithoutResult(
        status -> {
          AuthenticatedSession session =
              sessions
                  .findByIdAndRevokedAtIsNullAndExpiresAtAfter(sessionId, clock.instant())
                  .orElse(null);
          if (session != null) {
            if (!session.getAccountId().equals(accountId)) {
              throw new AccessDeniedException("Only the session actor may log out");
            }
            session.revoke(clock.instant());
          }
        });
  }

  public static String digest(String value) {
    try {
      byte[] digest =
          MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
      return HexFormat.of().formatHex(digest);
    } catch (NoSuchAlgorithmException exception) {
      throw new IllegalStateException("Session digest is unavailable");
    }
  }

  private AccessResult createParentalChallenge(
      VerifiedIdentityService.VerifiedIdentity identity, String consentVersion) {
    Instant now = clock.instant();
    UUID challengeId = UUID.randomUUID();
    String bindingValue = randomValue();
    String subjectDigest = digest(identity.subjectReference());
    EncryptedValue identityEnvelope =
        requiredEncryption()
            .encrypt(
                subjectDigest,
                Purpose.IDENTITY,
                identityPayload(identity).getBytes(StandardCharsets.UTF_8));
    EncryptedValue consentEnvelope =
        requiredEncryption()
            .encrypt(
                subjectDigest,
                Purpose.PROFILE,
                consentPayload(consentVersion, now).getBytes(StandardCharsets.UTF_8));
    PendingAccess pending =
        new PendingAccess(
            challengeId,
            subjectDigest,
            digest(bindingValue),
            identity.role().name(),
            identity.ageCategory().name(),
            identityEnvelope.formatVersion(),
            identityEnvelope.keyVersion(),
            identityEnvelope.nonce(),
            identityEnvelope.ciphertext(),
            consentEnvelope.formatVersion(),
            consentEnvelope.keyVersion(),
            consentEnvelope.nonce(),
            consentEnvelope.ciphertext(),
            now.plus(PENDING_LIFETIME));
    transactions.executeWithoutResult(
        status -> {
          pendingAccesses.deleteByExpiresAtBefore(now);
          pendingAccesses.save(pending);
        });
    return new AccessResult(
        new AccessOutcome("PARENTAL_AUTHORIZATION_REQUIRED", challengeId, null, null),
        null,
        null,
        bindingValue);
  }

  private PendingAccess consumePending(UUID challengeId, String bindingValue) {
    return transactions.execute(
        status -> {
          PendingAccess pending = pendingAccesses.findById(challengeId).orElse(null);
          Instant now = clock.instant();
          if (pending == null) {
            return null;
          }
          if (pending.getExpiresAt().compareTo(now) <= 0) {
            pendingAccesses.delete(pending);
            return null;
          }
          if (!MessageDigest.isEqual(
                  pending.getBindingDigest().getBytes(StandardCharsets.US_ASCII),
                  digest(bindingValue).getBytes(StandardCharsets.US_ASCII))
              || pendingAccesses.consumeIfActive(challengeId, now) != 1) {
            return null;
          }
          return pendingAccesses.findById(challengeId).orElse(null);
        });
  }

  private void deletePending(UUID challengeId) {
    transactions.executeWithoutResult(status -> pendingAccesses.deleteById(challengeId));
  }

  private AccessResult activate(
      VerifiedIdentityService.VerifiedIdentity identity,
      String consentVersion,
      EncryptedValue identityEnvelope,
      EncryptedValue consentEnvelope,
      String entityCode) {
    String subjectDigest = digest(identity.subjectReference());
    EncryptedValue protectedIdentity =
        identityEnvelope == null
            ? requiredEncryption()
                .encrypt(
                    subjectDigest,
                    Purpose.IDENTITY,
                    identityPayload(identity).getBytes(StandardCharsets.UTF_8))
            : identityEnvelope;
    EncryptedValue protectedConsent =
        consentEnvelope == null
            ? requiredEncryption()
                .encrypt(
                    subjectDigest,
                    Purpose.PROFILE,
                    consentPayload(consentVersion, clock.instant())
                        .getBytes(StandardCharsets.UTF_8))
            : consentEnvelope;
    return activate(
        subjectDigest,
        identity.role().name(),
        identity.ageCategory().name(),
        protectedIdentity,
        protectedConsent,
        entityCode);
  }

  private AccessResult activate(
      String subjectDigest,
      String role,
      String ageCategory,
      EncryptedValue identityEnvelope,
      EncryptedValue consentEnvelope,
      String entityCode) {
    return transactions.execute(
        status -> {
          Account account = accounts.findByIdentityDigest(subjectDigest).orElse(null);
          boolean accountCreated = account == null;
          if (accountCreated) {
            UUID accountId = UUID.randomUUID();
            account =
                accounts.save(
                    new Account(
                        accountId,
                        subjectDigest,
                        role,
                        ageCategory,
                        identityEnvelope.formatVersion(),
                        identityEnvelope.keyVersion(),
                        identityEnvelope.nonce(),
                        identityEnvelope.ciphertext(),
                        consentEnvelope.formatVersion(),
                        consentEnvelope.keyVersion(),
                        consentEnvelope.nonce(),
                        consentEnvelope.ciphertext(),
                        clock.instant()));
          } else if (!account.getRole().equals(role)) {
            return AccessResult.refused();
          }
          if (entityCode != null && !"CALLER".equals(account.getRole())) {
            account.setEntityCode(entityCode);
          }
          if (!"CALLER".equals(account.getRole())
              && !("HELPER".equals(account.getRole()) || "SUPERVISOR".equals(account.getRole()))) {
            return AccessResult.refused();
          }
          Instant now = clock.instant().truncatedTo(ChronoUnit.MICROS);
          UUID sessionId = UUID.randomUUID();
          String token = randomValue();
          String csrfToken = randomValue();
          Instant expiresAt = now.plus(SESSION_LIFETIME);
          AuthenticatedSession session =
              sessions.save(
                  new AuthenticatedSession(
                      sessionId,
                      account.getId(),
                      digest(token),
                      csrfToken,
                      account.getRole(),
                      ageCategory,
                      "ORDINARY",
                      now,
                      expiresAt));
          return new AccessResult(
              new AccessOutcome("AUTHENTICATED", null, sessionDto(session), accountCreated),
              token,
              csrfToken,
              null);
        });
  }

  private static AccessSession sessionDto(AuthenticatedSession session) {
    return new AccessSession(
        session.getId(),
        session.getRole(),
        true,
        session.getMode(),
        session.getExpiresAt(),
        session.getAgeCategory());
  }

  private static String identityPayload(VerifiedIdentityService.VerifiedIdentity identity) {
    return identity.subjectReference()
        + "\n"
        + identity.dateOfBirth()
        + "\n"
        + identity.role().name()
        + "\n"
        + identity.ageCategory().name()
        + "\n"
        + identity.givenName()
        + "\n"
        + identity.familyName()
        + (identity.phoneNumber() == null ? "" : "\n" + identity.phoneNumber());
  }

  private static String consentPayload(String version, Instant recordedAt) {
    return "ACCEPTED\n" + version + "\n" + recordedAt;
  }

  private static String randomValue() {
    byte[] value = new byte[32];
    RANDOM.nextBytes(value);
    return Base64.getUrlEncoder().withoutPadding().encodeToString(value);
  }

  private AuthenticatedEncryptionService requiredEncryption() {
    if (encryption == null) {
      throw new EncryptionUnavailableException();
    }
    return encryption;
  }

  @JsonInclude(JsonInclude.Include.NON_NULL)
  public record AccessOutcome(
      String status, UUID accessChallengeId, AccessSession session, Boolean accountCreated) {}

  public record AccessSession(
      UUID sessionId,
      String role,
      boolean authenticated,
      String mode,
      Instant expiresAt,
      String ageCategory) {}

  public record AccessResult(
      AccessOutcome outcome, String sessionToken, String csrfToken, String pendingBinding) {
    private static AccessResult refused() {
      return new AccessResult(new AccessOutcome("REFUSED", null, null, null), null, null, null);
    }

    private static AccessResult expired() {
      return new AccessResult(new AccessOutcome("EXPIRED", null, null, null), null, null, null);
    }

    private static AccessResult cancelled() {
      return new AccessResult(new AccessOutcome("CANCELLED", null, null, null), null, null, null);
    }
  }

  public static final class EncryptionUnavailableException extends RuntimeException {
    public EncryptionUnavailableException() {
      super("Access data protection is unavailable");
    }
  }
}
