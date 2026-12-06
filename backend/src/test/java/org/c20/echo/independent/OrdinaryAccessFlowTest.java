package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.concurrent.CompletableFuture;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.Account;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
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

class OrdinaryAccessFlowTest {
  private final Clock clock = Clock.fixed(Instant.parse("2026-11-30T12:00:00Z"), ZoneOffset.UTC);
  private AccountRepository accounts;
  private AuthenticatedSessionRepository sessions;
  private PendingAccessRepository pending;
  private VerifiedIdentityService identities;
  private AccessService service;

  @BeforeEach
  void setUp() {
    accounts = mock(AccountRepository.class);
    sessions = mock(AuthenticatedSessionRepository.class);
    pending = mock(PendingAccessRepository.class);
    identities = mock(VerifiedIdentityService.class);
    PlatformTransactionManager transactionManager = mock(PlatformTransactionManager.class);
    TransactionStatus transactionStatus = mock(TransactionStatus.class);
    when(transactionManager.getTransaction(any())).thenReturn(transactionStatus);

    AuthenticatedEncryptionService encryption = mock(AuthenticatedEncryptionService.class);
    EncryptedValue identityEnvelope =
        new EncryptedValue("AES-GCM", "v1", "identity-nonce", "identity-ciphertext");
    EncryptedValue consentEnvelope =
        new EncryptedValue("AES-GCM", "v1", "consent-nonce", "consent-ciphertext");
    when(encryption.encrypt(any(), any(), any())).thenReturn(identityEnvelope, consentEnvelope);

    @SuppressWarnings("unchecked")
    ObjectProvider<AuthenticatedEncryptionService> provider = mock(ObjectProvider.class);
    when(provider.getIfAvailable()).thenReturn(encryption);

    service =
        new AccessService(
            accounts, sessions, pending, identities, provider, clock, transactionManager);
  }

  @Test
  @DisplayName("TC_1.1 - RF_GA_4 provider denial opens no session")
  void tc11ProviderDenial() {
    when(identities.authenticate()).thenReturn(CompletableFuture.completedFuture(null));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("ADULT", true, "echo-access-v1", "SPID")
            .toCompletableFuture()
            .join();

    assertEquals("REFUSED", result.outcome().status());
    assertNull(result.outcome().session());
    assertNull(result.sessionToken());
  }

  @Test
  @DisplayName("TC_1.2 - RF_GA_6 under-14 is refused before registration")
  void tc12Under14Refused() {
    VerifiedIdentityService.VerifiedIdentity identity =
        new VerifiedIdentityService.VerifiedIdentity(
            "minor-subject",
            IdentityProvider.Role.CALLER,
            IdentityProvider.AgeCategory.UNDER_14,
            LocalDate.of(2015, 5, 15),
            "Test",
            "Minor");
    when(identities.authenticate()).thenReturn(CompletableFuture.completedFuture(identity));
    when(identities.verifyQualification(IdentityProvider.Role.CALLER))
        .thenReturn(CompletableFuture.completedFuture(true));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("UNDER_14", true, "echo-access-v1", "CIE")
            .toCompletableFuture()
            .join();

    assertEquals("REFUSED", result.outcome().status());
    assertNull(result.outcome().session());
  }

  @Test
  @DisplayName("TC_1.3 - RF_GA_1 adult first access creates one account")
  void tc13FirstAdultAccessCreatesAccount() {
    VerifiedIdentityService.VerifiedIdentity identity =
        new VerifiedIdentityService.VerifiedIdentity(
            "adult-01",
            IdentityProvider.Role.CALLER,
            IdentityProvider.AgeCategory.ADULT,
            LocalDate.of(2002, 1, 1),
            "TestGiven01",
            "TestFamily01");
    when(identities.authenticate()).thenReturn(CompletableFuture.completedFuture(identity));
    when(identities.verifyQualification(IdentityProvider.Role.CALLER))
        .thenReturn(CompletableFuture.completedFuture(true));
    when(accounts.findByIdentityDigest(any())).thenReturn(Optional.empty());
    when(accounts.save(any(Account.class))).thenAnswer(invocation -> invocation.getArgument(0));
    when(sessions.save(any(AuthenticatedSession.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("ADULT", true, "echo-access-v1", "SPID")
            .toCompletableFuture()
            .join();

    assertEquals("AUTHENTICATED", result.outcome().status());
    assertTrue(result.outcome().accountCreated());
  }

  @Test
  @DisplayName("TC_1.4 - RF_GA_4 existing adult access reuses account")
  void tc14ExistingAdultAccessReusesAccount() {
    VerifiedIdentityService.VerifiedIdentity identity =
        new VerifiedIdentityService.VerifiedIdentity(
            "adult-02",
            IdentityProvider.Role.CALLER,
            IdentityProvider.AgeCategory.ADULT,
            LocalDate.of(2004, 1, 1),
            "TestGiven02",
            "TestFamily02");
    Account existing =
        new Account(
            java.util.UUID.randomUUID(),
            "adult-digest",
            "CALLER",
            "ADULT",
            "AES-GCM",
            "v1",
            "nonce",
            "ciphertext",
            "AES-GCM",
            "v1",
            "nonce",
            "consent",
            clock.instant());
    when(identities.authenticate()).thenReturn(CompletableFuture.completedFuture(identity));
    when(identities.verifyQualification(IdentityProvider.Role.CALLER))
        .thenReturn(CompletableFuture.completedFuture(true));
    when(accounts.findByIdentityDigest(any())).thenReturn(Optional.of(existing));
    when(sessions.save(any(AuthenticatedSession.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));

    AccessService.AccessResult result =
        service
            .startOrdinaryAccess("ADULT", true, "echo-access-v1", "CIE")
            .toCompletableFuture()
            .join();

    assertEquals("AUTHENTICATED", result.outcome().status());
    assertTrue(Boolean.FALSE.equals(result.outcome().accountCreated()));
  }
}
