package org.c20.echo.access;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Duration;
import java.util.HashSet;
import java.util.concurrent.Executors;
import org.c20.echo.EchoApplication;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.c20.echo.integrations.MockExternalServicesFactory.Outcome;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

class DemoIdentityAccessTest {
  @Test
  void disabledOrNegativeProviderDoesNotAuthenticateDemoIdentities() {
    var scheduler = Executors.newSingleThreadScheduledExecutor();
    try {
      for (var outcome : new Outcome[] {Outcome.SUCCESS, Outcome.NEGATIVE}) {
        var settings =
            new MockExternalServicesFactory.SimulationSettings(
                outcome,
                Outcome.SUCCESS,
                Outcome.SUCCESS,
                Outcome.SUCCESS,
                Outcome.SUCCESS,
                Outcome.SUCCESS,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.ADULT,
                Duration.ZERO,
                Duration.ofSeconds(2));
        var disabled = new MockExternalServicesFactory(settings, scheduler).identityProvider();
        assertFalse(disabled.supportsDemoIdentities());
        assertFalse(
            disabled
                .authenticateDemo("SUPERVISOR_ADULT")
                .toCompletableFuture()
                .join()
                .authenticated());
        var enabled = new MockExternalServicesFactory(settings, scheduler, true).identityProvider();
        assertTrue(enabled.supportsDemoIdentities());
        assertFalse(
            enabled.authenticateDemo("INVALID").toCompletableFuture().join().authenticated());
        assertEquals(
            outcome == Outcome.SUCCESS,
            enabled
                .authenticateDemo("SUPERVISOR_ADULT")
                .toCompletableFuture()
                .join()
                .authenticated());
      }
    } finally {
      scheduler.shutdownNow();
    }
  }

  @Test
  void demoAccountsRemainSeparateAndPassExistingAdmissionChecks() {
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
              "--echo.client.allowed-origins=https://echo.example.test",
              "--echo.simulation.demo-identities-enabled=true")) {
        var service = context.getBean(AccessService.class);
        var accounts = context.getBean(AccountRepository.class);
        var sessions = context.getBean(AuthenticatedSessionRepository.class);
        assertTrue(service.supportsDemoIdentities());
        for (String identity : new String[] {"HELPER_ADULT", "SUPERVISOR_ADULT"}) {
          assertEquals("REFUSED", admit(service, "ADULT", identity, null).outcome().status());
          assertEquals("REFUSED", admit(service, "ADULT", identity, "WRONG").outcome().status());
        }
        assertEquals(
            "REFUSED", admit(service, "MINOR", "HELPER_ADULT", "ECHO-PARTNER").outcome().status());
        assertEquals("REFUSED", admit(service, "ADULT", "CALLER_MINOR", null).outcome().status());
        assertEquals(0, accounts.count());
        assertEquals(0, sessions.count());
        var caller = admit(service, "ADULT", "CALLER_ADULT", null);
        var helper = admit(service, "ADULT", "HELPER_ADULT", "ECHO-PARTNER");
        var supervisor = admit(service, "ADULT", "SUPERVISOR_ADULT", "ECHO-PARTNER");
        var pending = admit(service, "MINOR", "CALLER_MINOR", null);
        assertEquals("PARENTAL_AUTHORIZATION_REQUIRED", pending.outcome().status());
        assertNull(pending.sessionToken());
        var minor =
            service
                .requestParentalAuthorization(
                    pending.outcome().accessChallengeId(), pending.pendingBinding())
                .toCompletableFuture()
                .join();
        assertEquals("CALLER", caller.outcome().session().role());
        assertEquals("HELPER", helper.outcome().session().role());
        assertEquals("SUPERVISOR", supervisor.outcome().session().role());
        assertEquals("MINOR", minor.outcome().session().ageCategory());
        var accountIds = new HashSet<java.util.UUID>();
        for (var admission : new AccessService.AccessResult[] {caller, helper, supervisor, minor}) {
          assertEquals("AUTHENTICATED", admission.outcome().status());
          var sessionId = admission.outcome().session().sessionId();
          assertEquals(admission.outcome().session(), service.session(sessionId));
          accountIds.add(sessions.findById(sessionId).orElseThrow().getAccountId());
        }
        assertEquals(4, accountIds.size());
        assertEquals(4, accounts.count());
        var again = admit(service, "ADULT", "HELPER_ADULT", "ECHO-PARTNER");
        assertEquals(Boolean.FALSE, again.outcome().accountCreated());
        assertNotEquals(helper.sessionToken(), again.sessionToken());
        assertEquals(4, accounts.count());
      }
    }
  }

  private static AccessService.AccessResult admit(
      AccessService service, String age, String identity, String entityCode) {
    return service
        .startOrdinaryAccess(age, true, AccessService.NOTICE_VERSION, "SPID", entityCode, identity)
        .toCompletableFuture()
        .join();
  }
}
