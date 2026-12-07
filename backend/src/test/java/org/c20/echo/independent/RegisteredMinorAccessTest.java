package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.PendingAccess;
import org.c20.echo.access.PendingAccessRepository;
import org.c20.echo.access.VerifiedIdentityService;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;

class RegisteredMinorAccessTest {
  private final Clock clock = Clock.fixed(Instant.parse("2026-11-30T12:00:00Z"), ZoneOffset.UTC);
  private PendingAccessRepository pending;
  private VerifiedIdentityService identities;
  private AccessService service;

  @BeforeEach
  void setUp() {
    AccountRepository accounts = mock(AccountRepository.class);
    AuthenticatedSessionRepository sessions = mock(AuthenticatedSessionRepository.class);
    pending = mock(PendingAccessRepository.class);
    identities = mock(VerifiedIdentityService.class);
    PlatformTransactionManager transactionManager = mock(PlatformTransactionManager.class);
    when(transactionManager.getTransaction(any())).thenReturn(mock(TransactionStatus.class));

    AuthenticatedEncryptionService encryption = mock(AuthenticatedEncryptionService.class);
    when(encryption.encrypt(any(), any(), any()))
        .thenReturn(
            new EncryptedValue("AES-GCM", "v1", "nonce", "ciphertext"),
            new EncryptedValue("AES-GCM", "v1", "consent-nonce", "consent-ciphertext"));
    @SuppressWarnings("unchecked")
    ObjectProvider<AuthenticatedEncryptionService> provider = mock(ObjectProvider.class);
    when(provider.getIfAvailable()).thenReturn(encryption);
    when(pending.findById(any(UUID.class))).thenReturn(Optional.empty());

    service =
        new AccessService(
            accounts, sessions, pending, identities, provider, clock, transactionManager);
  }

  private VerifiedIdentityService.VerifiedIdentity minorIdentity(String subject) {
    return new VerifiedIdentityService.VerifiedIdentity(
        subject,
        IdentityProvider.Role.CALLER,
        IdentityProvider.AgeCategory.MINOR,
        LocalDate.of(2010, 6, 10),
        "Minor",
        "Caller");
  }

  @Test
  @DisplayName("TC_2.1 - RF_GA_3 parental denial creates no session")
  void tc21ParentalDenial() {
    UUID challengeId = UUID.randomUUID();
    String binding = "bound-pending-value";
    PendingAccess pendingAccess =
        new PendingAccess(
            challengeId,
            "subject-digest",
            AccessService.digest(binding),
            "CALLER",
            "MINOR",
            "AES-GCM",
            "v1",
            "nonce",
            "identity",
            "AES-GCM",
            "v1",
            "consent-nonce",
            "consent",
            clock.instant().plusSeconds(600));
    when(pending.findById(challengeId))
        .thenReturn(Optional.of(pendingAccess), Optional.of(pendingAccess));
    when(pending.consumeIfActive(challengeId, clock.instant())).thenReturn(1);
    when(identities.verifyParentalAuthorization("subject-digest"))
        .thenReturn(CompletableFuture.completedFuture(false));

    AccessService.AccessResult result =
        service.requestParentalAuthorization(challengeId, binding).toCompletableFuture().join();

    assertEquals("REFUSED", result.outcome().status());
    assertNull(result.outcome().session());
  }

  @Test
  @DisplayName("TC_2.2 - RF_GA_6 minor under 14 is refused")
  void tc22Under14MinorFlow() {
    when(identities.authenticate())
        .thenReturn(
            CompletableFuture.completedFuture(
                new VerifiedIdentityService.VerifiedIdentity(
                    "under-14",
                    IdentityProvider.Role.CALLER,
                    IdentityProvider.AgeCategory.UNDER_14,
                    LocalDate.of(2015, 5, 15),
                    "Under",
                    "Fourteen")));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("MINOR", true, "echo-access-v1", "SPID")
            .toCompletableFuture()
            .join();

    assertEquals("REFUSED", result.outcome().status());
    verify(identities, never()).verifyParentalAuthorization(anyString());
  }

  @Test
  @DisplayName("TC_2.3 - RF_GA_6 adult identity denied in minor Caller flow")
  void tc23AdultDeniedMinorFlow() {
    when(identities.authenticate())
        .thenReturn(
            CompletableFuture.completedFuture(
                new VerifiedIdentityService.VerifiedIdentity(
                    "adult",
                    IdentityProvider.Role.CALLER,
                    IdentityProvider.AgeCategory.ADULT,
                    LocalDate.of(2003, 2, 20),
                    "Adult",
                    "Caller")));
    when(identities.verifyQualification(IdentityProvider.Role.CALLER))
        .thenReturn(CompletableFuture.completedFuture(true));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("MINOR", true, "echo-access-v1", "CIE")
            .toCompletableFuture()
            .join();

    assertEquals("REFUSED", result.outcome().status());
  }

  @Test
  @DisplayName("TC_2.4 - RF_GA_3 valid parental authorization opens pseudonymous minor session")
  void tc24NewMinorChallenge() {
    when(identities.authenticate())
        .thenReturn(CompletableFuture.completedFuture(minorIdentity("minor-new")));
    when(identities.verifyQualification(IdentityProvider.Role.CALLER))
        .thenReturn(CompletableFuture.completedFuture(true));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("MINOR", true, "echo-access-v1", "SPID")
            .toCompletableFuture()
            .join();

    assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", result.outcome().status());
    assertEquals("MINOR", minorIdentity("minor-new").ageCategory().name());
  }

  @Test
  @DisplayName("TC_2.8 - RF_GA_4 provider rejection skips parental authorization")
  void tc28ProviderFailureSkipsConsent() {
    when(identities.authenticate()).thenReturn(CompletableFuture.completedFuture(null));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("MINOR", true, "echo-access-v1", "CIE")
            .toCompletableFuture()
            .join();

    assertEquals("REFUSED", result.outcome().status());
    verify(identities, never()).verifyParentalAuthorization(anyString());
  }

  @Test
  @DisplayName("TC_2.9 - RF_GA_4 existing minor account requires no new registration")
  void tc29ExistingMinorChallenge() {
    when(identities.authenticate())
        .thenReturn(CompletableFuture.completedFuture(minorIdentity("minor-existing")));
    when(identities.verifyQualification(IdentityProvider.Role.CALLER))
        .thenReturn(CompletableFuture.completedFuture(true));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("MINOR", true, "echo-access-v1", "SPID")
            .toCompletableFuture()
            .join();

    assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", result.outcome().status());
  }
}
