package org.c20.echo.access;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.concurrent.CompletableFuture;
import org.c20.echo.EchoApplication;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.springframework.transaction.PlatformTransactionManager;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

class MinorAuthorizationRegressionTest {
  private static final Clock CLOCK =
      Clock.fixed(Instant.parse("2026-11-30T12:00:00Z"), ZoneOffset.UTC);
  private static final String SUBJECT = "synthetic-minor-03";
  private static final String DIGEST = AccessService.digest(SUBJECT);

  // Supplemental application regression for the TC_2.4 and TC_2.9 backend flows.
  @Test
  @DisplayName("TC_2.4 and TC_2.9 - simulated consent creates and reuses a minor account")
  void parentalAuthorizationCreatesThenReusesOnlyTheMinorAccount() {
    try (PostgreSQLContainer database =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      database.start();
      try (var context =
          SpringApplication.run(
              EchoApplication.class,
              "--server.port=0",
              "--spring.datasource.url=" + database.getJdbcUrl(),
              "--spring.datasource.username=" + database.getUsername(),
              "--spring.datasource.password=" + database.getPassword(),
              "--echo.encryption.key=" + "01".repeat(32),
              "--echo.client.allowed-origins=https://echo.example.test")) {
        var accounts = context.getBean(AccountRepository.class);
        var sessions = context.getBean(AuthenticatedSessionRepository.class);
        var pending = context.getBean(PendingAccessRepository.class);
        var provider = mock(IdentityProvider.class);
        var factory = mock(ExternalServicesFactory.class);
        when(factory.identityProvider()).thenReturn(provider);
        var identities = new VerifiedIdentityService(factory, CLOCK);
        var identity =
            new IdentityProvider.AuthenticationResult(
                true,
                SUBJECT,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.MINOR,
                LocalDate.of(2010, 6, 10),
                "TestGiven03",
                "TestFamily03");
        when(provider.authenticate()).thenReturn(CompletableFuture.completedFuture(identity));
        when(provider.verifyParentalAuthorization(DIGEST))
            .thenReturn(
                CompletableFuture.completedFuture(
                    new IdentityProvider.ParentalAuthorizationResult(true)));
        var service =
            new AccessService(
                accounts,
                sessions,
                pending,
                identities,
                context.getBeanProvider(AuthenticatedEncryptionService.class),
                CLOCK,
                context.getBean(PlatformTransactionManager.class));

        var firstChallenge = challenge(service);
        assertEquals(0, accounts.count());
        assertEquals(0, sessions.count());
        assertEquals(
            "EXPIRED",
            service
                .requestParentalAuthorization(
                    firstChallenge.outcome().accessChallengeId(), "wrong-binding")
                .toCompletableFuture()
                .join()
                .outcome()
                .status());
        assertEquals(0, sessions.count());
        verify(provider, never()).verifyParentalAuthorization(DIGEST);
        var first = authorize(service, firstChallenge);
        assertSession(service, first, true);
        assertEquals(1, accounts.count());
        assertEquals(1, sessions.count());
        var account = accounts.findByIdentityDigest(DIGEST).orElseThrow();
        assertEquals("MINOR", account.getAgeCategory());
        assertEquals(
            account.getId(),
            sessions.findById(first.outcome().session().sessionId()).orElseThrow().getAccountId());
        assertTrue(pending.findById(firstChallenge.outcome().accessChallengeId()).isEmpty());
        assertEquals("EXPIRED", authorize(service, firstChallenge).outcome().status());
        assertEquals(1, sessions.count());

        var secondChallenge = challenge(service);
        assertEquals(1, accounts.count());
        assertEquals(1, sessions.count());
        var second = authorize(service, secondChallenge);
        assertSession(service, second, false);
        assertEquals(1, accounts.count());
        assertEquals(2, sessions.count());
        assertEquals(
            account.getId(),
            sessions.findById(second.outcome().session().sessionId()).orElseThrow().getAccountId());
        assertNotEquals(
            first.outcome().session().sessionId(), second.outcome().session().sessionId());
        assertNotEquals(first.sessionToken(), second.sessionToken());
        verify(provider, times(2)).verifyParentalAuthorization(DIGEST);
      }
    }
  }

  private static AccessService.AccessResult challenge(AccessService service) {
    var result =
        service
            .startOrdinaryAccess("MINOR", true, AccessService.NOTICE_VERSION, "SPID")
            .toCompletableFuture()
            .join();
    assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", result.outcome().status());
    assertNotNull(result.outcome().accessChallengeId());
    assertNotNull(result.pendingBinding());
    assertNull(result.outcome().session());
    assertNull(result.sessionToken());
    assertNull(result.outcome().accountCreated());
    return result;
  }

  private static AccessService.AccessResult authorize(
      AccessService service, AccessService.AccessResult challenge) {
    return service
        .requestParentalAuthorization(
            challenge.outcome().accessChallengeId(), challenge.pendingBinding())
        .toCompletableFuture()
        .join();
  }

  private static void assertSession(
      AccessService service, AccessService.AccessResult result, boolean created) {
    assertEquals("AUTHENTICATED", result.outcome().status());
    assertEquals(Boolean.valueOf(created), result.outcome().accountCreated());
    assertNull(result.outcome().accessChallengeId());
    assertNull(result.pendingBinding());
    assertNotNull(result.sessionToken());
    var session = result.outcome().session();
    assertNotNull(session);
    assertEquals("CALLER", session.role());
    assertEquals("MINOR", session.ageCategory());
    assertEquals("ORDINARY", session.mode());
    assertTrue(session.authenticated());
    assertEquals(session, service.session(session.sessionId()));
    var outcome = result.outcome().toString();
    assertFalse(outcome.contains(SUBJECT));
    assertFalse(outcome.contains("TestGiven03"));
    assertFalse(outcome.contains("TestFamily03"));
    assertFalse(outcome.contains(DIGEST));
  }
}
