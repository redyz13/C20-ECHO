package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.time.Duration;
import java.util.Optional;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.c20.echo.integrations.EmergencyHandoverProvider;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.GeolocationProvider;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class EmergencyHandoverSimulationTest {
  private final ScheduledExecutorService scheduler = new ScheduledThreadPoolExecutor(2);

  @AfterEach
  void stopScheduler() {
    scheduler.shutdownNow();
  }

  @Test
  @DisplayName("IV_1_4d571d891f78fe2f RNF_IN_3 - emergency handover confirms transfer")
  void successfulHandoverReportsConfirmation() throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofSeconds(1));

    EmergencyHandoverProvider.HandoverResult result =
        factory
            .emergencyHandoverProvider()
            .transfer()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertEquals(EmergencyHandoverProvider.Status.CONFIRMED, result.status());
  }

  @Test
  @DisplayName(
      "IV_1_4d571d891f78fe2f RNF_IN_3 - pending emergency handover is distinct from confirmation")
  void negativeHandoverReportsPending() throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.NEGATIVE,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofSeconds(1));

    EmergencyHandoverProvider.HandoverResult result =
        factory
            .emergencyHandoverProvider()
            .transfer()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertEquals(EmergencyHandoverProvider.Status.PENDING, result.status());
  }

  @Test
  @DisplayName(
      "IV_1_4d571d891f78fe2f RNF_IN_3 - handover provider failure is not reported as confirmation")
  void handoverProviderErrorReportsFailure() throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.ERROR,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofSeconds(1));

    EmergencyHandoverProvider.HandoverResult result =
        factory
            .emergencyHandoverProvider()
            .transfer()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertEquals(EmergencyHandoverProvider.Status.ERROR, result.status());
  }

  @Test
  @DisplayName("IV_1_4d571d891f78fe2f RNF_IN_3 - handover timeout remains explicit")
  void handoverTimeoutDoesNotBecomeAResult() {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.TIMEOUT,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofMillis(30));

    ExecutionException failure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .emergencyHandoverProvider()
                    .transfer()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(failure.getCause() instanceof TimeoutException);
  }

  @Test
  @DisplayName("IV_1_4d571d891f78fe2f RNF_IN_3 - available simulated geolocation is returned")
  void availableLocationIsProvided() throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofSeconds(1));

    Optional<GeolocationProvider.SimulatedLocation> location =
        factory.geolocationProvider().locate().toCompletableFuture().get(1, TimeUnit.SECONDS);

    assertTrue(location.isPresent());
    assertFalse(location.orElseThrow().regionCode().isBlank());
  }

  @Test
  @DisplayName(
      "IV_1_4d571d891f78fe2f RNF_IN_3 - unavailable simulated geolocation is not fabricated")
  void unavailableLocationIsEmpty() throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.NEGATIVE,
            Duration.ZERO,
            Duration.ofSeconds(1));

    Optional<GeolocationProvider.SimulatedLocation> location =
        factory.geolocationProvider().locate().toCompletableFuture().get(1, TimeUnit.SECONDS);

    assertTrue(location.isEmpty());
  }

  @Test
  @DisplayName("IV_1_4d571d891f78fe2f RNF_IN_3 - geolocation provider errors remain explicit")
  void geolocationProviderErrorRemainsExplicit() {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.ERROR,
            Duration.ZERO,
            Duration.ofSeconds(1));

    ExecutionException failure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .geolocationProvider()
                    .locate()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(failure.getCause() instanceof MockExternalServicesFactory.ExternalProviderException);
  }

  @Test
  @DisplayName("IV_1_4d571d891f78fe2f RNF_IN_3 - geolocation provider timeouts remain explicit")
  void geolocationProviderTimeoutRemainsExplicit() {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.TIMEOUT,
            Duration.ZERO,
            Duration.ofMillis(30));

    ExecutionException failure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .geolocationProvider()
                    .locate()
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(failure.getCause() instanceof TimeoutException);
  }

  private ExternalServicesFactory factory(
      MockExternalServicesFactory.Outcome handoverOutcome,
      MockExternalServicesFactory.Outcome geolocationOutcome,
      Duration delay,
      Duration timeout) {
    MockExternalServicesFactory.SimulationSettings settings =
        new MockExternalServicesFactory.SimulationSettings(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            handoverOutcome,
            geolocationOutcome,
            IdentityProvider.Role.CALLER,
            IdentityProvider.AgeCategory.ADULT,
            delay,
            timeout);
    return new MockExternalServicesFactory(settings, scheduler);
  }
}
