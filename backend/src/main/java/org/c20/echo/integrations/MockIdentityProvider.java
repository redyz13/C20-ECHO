package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Semaphore;

final class MockIdentityProvider implements IdentityProvider {
  private final MockExternalServicesFactory.SimulationSettings settings;
  private final ScheduledExecutorService scheduler;
  private final Semaphore inFlight;

  MockIdentityProvider(
      MockExternalServicesFactory.SimulationSettings settings,
      ScheduledExecutorService scheduler,
      Semaphore inFlight) {
    this.settings = settings;
    this.scheduler = scheduler;
    this.inFlight = inFlight;
  }

  @Override
  public CompletionStage<AuthenticationResult> authenticate() {
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        settings.identityAuthentication(),
        () ->
            new AuthenticationResult(
                true,
                "simulated-subject",
                settings.identityRole(),
                settings.identityAgeCategory(),
                AuthenticationResult.syntheticBirthDate(settings.identityAgeCategory()),
                "SimulatedGiven",
                "SimulatedFamily"),
        () ->
            new AuthenticationResult(
                false, "", settings.identityRole(), settings.identityAgeCategory(), null));
  }

  @Override
  public CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization() {
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        settings.parentalAuthorization(),
        () -> new ParentalAuthorizationResult(true),
        () -> new ParentalAuthorizationResult(false));
  }
}
