package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertFalse;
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
import org.c20.echo.integrations.PartnerQualificationProvider;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;

class PartnerQualificationSimulationTest {
  private final ScheduledExecutorService scheduler = new ScheduledThreadPoolExecutor(2);

  @AfterEach
  void stopScheduler() {
    scheduler.shutdownNow();
  }

  @ParameterizedTest
  @EnumSource(PartnerQualificationProvider.QualificationRole.class)
  @DisplayName(
      "IV_1_8816d17dacd4dacc RNF_IN_2 - positive qualifications are available for Helper and Supervisor")
  void positiveQualificationIsReportedForBothRoles(
      PartnerQualificationProvider.QualificationRole role) throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofSeconds(1));

    PartnerQualificationProvider.QualificationResult result =
        factory
            .partnerQualificationProvider()
            .verify(role)
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertTrue(result.qualified());
  }

  @ParameterizedTest
  @EnumSource(PartnerQualificationProvider.QualificationRole.class)
  @DisplayName(
      "IV_1_8816d17dacd4dacc RNF_IN_2 - negative qualifications are reported for Helper and Supervisor")
  void negativeQualificationIsReportedForBothRoles(
      PartnerQualificationProvider.QualificationRole role) throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.NEGATIVE,
            MockExternalServicesFactory.Outcome.NEGATIVE,
            Duration.ZERO,
            Duration.ofSeconds(1));

    PartnerQualificationProvider.QualificationResult result =
        factory
            .partnerQualificationProvider()
            .verify(role)
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS);

    assertFalse(result.qualified());
  }

  @ParameterizedTest
  @EnumSource(PartnerQualificationProvider.QualificationRole.class)
  @DisplayName(
      "IV_1_8816d17dacd4dacc RNF_IN_2 - provider errors remain explicit for Helper and Supervisor")
  void providerErrorDoesNotCreateQualification(
      PartnerQualificationProvider.QualificationRole role) {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.ERROR,
            MockExternalServicesFactory.Outcome.ERROR,
            Duration.ZERO,
            Duration.ofSeconds(1));

    ExecutionException failure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .partnerQualificationProvider()
                    .verify(role)
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(failure.getCause() instanceof MockExternalServicesFactory.ExternalProviderException);
  }

  @ParameterizedTest
  @EnumSource(PartnerQualificationProvider.QualificationRole.class)
  @DisplayName(
      "IV_1_8816d17dacd4dacc RNF_IN_2 - provider timeouts remain explicit for Helper and Supervisor")
  void providerTimeoutDoesNotCreateQualification(
      PartnerQualificationProvider.QualificationRole role) {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.TIMEOUT,
            MockExternalServicesFactory.Outcome.TIMEOUT,
            Duration.ZERO,
            Duration.ofMillis(30));

    ExecutionException failure =
        assertThrows(
            ExecutionException.class,
            () ->
                factory
                    .partnerQualificationProvider()
                    .verify(role)
                    .toCompletableFuture()
                    .get(1, TimeUnit.SECONDS));

    assertTrue(failure.getCause() instanceof TimeoutException);
  }

  @Test
  @DisplayName(
      "IV_1_8816d17dacd4dacc RNF_IN_2 - Helper and Supervisor use independently configured outcomes")
  void eachRoleUsesItsConfiguredOutcome() throws Exception {
    ExternalServicesFactory factory =
        factory(
            MockExternalServicesFactory.Outcome.NEGATIVE,
            MockExternalServicesFactory.Outcome.SUCCESS,
            Duration.ZERO,
            Duration.ofSeconds(1));

    PartnerQualificationProvider provider = factory.partnerQualificationProvider();

    assertFalse(
        provider
            .verify(PartnerQualificationProvider.QualificationRole.HELPER)
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS)
            .qualified());
    assertTrue(
        provider
            .verify(PartnerQualificationProvider.QualificationRole.SUPERVISOR)
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS)
            .qualified());
  }

  private ExternalServicesFactory factory(
      MockExternalServicesFactory.Outcome helperOutcome,
      MockExternalServicesFactory.Outcome supervisorOutcome,
      Duration delay,
      Duration timeout) {
    MockExternalServicesFactory.SimulationSettings settings =
        new MockExternalServicesFactory.SimulationSettings(
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            helperOutcome,
            supervisorOutcome,
            MockExternalServicesFactory.Outcome.SUCCESS,
            MockExternalServicesFactory.Outcome.SUCCESS,
            IdentityProvider.Role.CALLER,
            IdentityProvider.AgeCategory.ADULT,
            delay,
            timeout);
    return new MockExternalServicesFactory(settings, scheduler);
  }
}
