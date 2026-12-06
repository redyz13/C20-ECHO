package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Semaphore;

final class MockEmergencyHandoverProvider implements EmergencyHandoverProvider {
  private final MockExternalServicesFactory.SimulationSettings settings;
  private final ScheduledExecutorService scheduler;
  private final Semaphore inFlight;

  MockEmergencyHandoverProvider(
      MockExternalServicesFactory.SimulationSettings settings,
      ScheduledExecutorService scheduler,
      Semaphore inFlight) {
    this.settings = settings;
    this.scheduler = scheduler;
    this.inFlight = inFlight;
  }

  @Override
  public CompletionStage<HandoverResult> transfer() {
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        settings.emergencyHandover(),
        () ->
            new HandoverResult(Status.CONFIRMED),
        () -> new HandoverResult(Status.PENDING));
  }
}
