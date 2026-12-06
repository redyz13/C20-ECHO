package org.c20.echo.integrations;

import java.util.Optional;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Semaphore;

final class MockGeolocationProvider implements GeolocationProvider {
  private final MockExternalServicesFactory.SimulationSettings settings;
  private final ScheduledExecutorService scheduler;
  private final Semaphore inFlight;

  MockGeolocationProvider(
      MockExternalServicesFactory.SimulationSettings settings,
      ScheduledExecutorService scheduler,
      Semaphore inFlight) {
    this.settings = settings;
    this.scheduler = scheduler;
    this.inFlight = inFlight;
  }

  @Override
  public CompletionStage<Optional<SimulatedLocation>> locate() {
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        settings.geolocation(),
        () -> Optional.of(new SimulatedLocation("TEST")),
        Optional::empty);
  }
}
