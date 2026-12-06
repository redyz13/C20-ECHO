package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Duration;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class IdentitySimulationTest {
  private final ScheduledExecutorService scheduler = new ScheduledThreadPoolExecutor(2);

  @AfterEach
  void stopScheduler() {
    scheduler.shutdownNow();
  }

  @Test
  @DisplayName(
      "IV_1_22d3f54c6f51f004 RNF_IN_1 - simulated identity and parental authorization success")
  void successfulVerificationUsesConfiguredIdentityAndAuthorization() throws Exception {
    ExternalServicesFactory factory =
        factory(
            settings(
                MockExternalServicesFactory.Outcome.SUCCESS,
                MockExternalServicesFactory.Outcome.SUCCESS,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.MINOR,
                Duration.ZERO,
                Duration.ofSeconds(1)));

    IdentityProvider.AuthenticationResult authentication =
        factory.identityProvider().authenticate().toCompletableFuture().get(1, TimeUnit.SECONDS);
    IdentityProvider.ParentalAuthorizationResult authorization =
        factory
            .identityProvider()
            .verifyParentalAuthorization()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertTrue(authentication.authenticated());
    assertNotNull(authentication.subjectReference());
    assertFalse(authentication.subjectReference().isBlank());
    assertEquals(IdentityProvider.Role.CALLER, authentication.role());
    assertEquals(IdentityProvider.AgeCategory.MINOR, authentication.ageCategory());
    assertTrue(authorization.authorized());
  }

  @Test
  @DisplayName(
      "IV_1_22d3f54c6f51f004 RNF_IN_1 - simulated identity refusal and parental authorization refusal")
  void negativeOutcomesAreReportedThroughTheInterface() throws Exception {
    ExternalServicesFactory factory =
        factory(
            settings(
                MockExternalServicesFactory.Outcome.NEGATIVE,
                MockExternalServicesFactory.Outcome.NEGATIVE,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.MINOR,
                Duration.ZERO,
                Duration.ofSeconds(1)));

    IdentityProvider.AuthenticationResult authentication =
        factory.identityProvider().authenticate().toCompletableFuture().get(1, TimeUnit.SECONDS);
    IdentityProvider.ParentalAuthorizationResult authorization =
        factory
            .identityProvider()
            .verifyParentalAuthorization()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertFalse(authentication.authenticated());
    assertFalse(authorization.authorized());
  }

  @Test
  @DisplayName("IV_1_22d3f54c6f51f004 RNF_IN_1 - identity provider errors remain explicit")
  void providerErrorsDoNotProduceSuccessfulResults() {
    ExternalServicesFactory factory =
        factory(
            settings(
                MockExternalServicesFactory.Outcome.ERROR,
                MockExternalServicesFactory.Outcome.ERROR,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.ADULT,
                Duration.ZERO,
                Duration.ofSeconds(1)));

    ExecutionException authenticationFailure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .identityProvider()
                    .authenticate()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));
    ExecutionException authorizationFailure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .identityProvider()
                    .verifyParentalAuthorization()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(
        authenticationFailure.getCause()
            instanceof MockExternalServicesFactory.ExternalProviderException);
    assertTrue(
        authorizationFailure.getCause()
            instanceof MockExternalServicesFactory.ExternalProviderException);
  }

  @Test
  @DisplayName("IV_1_22d3f54c6f51f004 RNF_IN_1 - identity provider timeout remains explicit")
  void providerTimeoutDoesNotProduceSuccessfulResults() {
    ExternalServicesFactory factory =
        factory(
            settings(
                MockExternalServicesFactory.Outcome.TIMEOUT,
                MockExternalServicesFactory.Outcome.TIMEOUT,
                IdentityProvider.Role.CALLER,
                IdentityProvider.AgeCategory.ADULT,
                Duration.ZERO,
                Duration.ofMillis(30)));

    ExecutionException authenticationFailure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .identityProvider()
                    .authenticate()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));
    ExecutionException authorizationFailure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .identityProvider()
                    .verifyParentalAuthorization()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(authenticationFailure.getCause() instanceof TimeoutException);
    assertTrue(authorizationFailure.getCause() instanceof TimeoutException);
  }

  private ExternalServicesFactory factory(MockExternalServicesFactory.SimulationSettings settings) {
    return new MockExternalServicesFactory(settings, scheduler);
  }

  private MockExternalServicesFactory.SimulationSettings settings(
      MockExternalServicesFactory.Outcome authentication,
      MockExternalServicesFactory.Outcome parentalAuthorization,
      IdentityProvider.Role role,
      IdentityProvider.AgeCategory ageCategory,
      Duration delay,
      Duration timeout) {
    return new MockExternalServicesFactory.SimulationSettings(
        authentication,
        parentalAuthorization,
        MockExternalServicesFactory.Outcome.SUCCESS,
        MockExternalServicesFactory.Outcome.SUCCESS,
        MockExternalServicesFactory.Outcome.SUCCESS,
        MockExternalServicesFactory.Outcome.SUCCESS,
        role,
        ageCategory,
        delay,
        timeout);
  }
}
