package org.c20.echo.integrations;

import java.util.concurrent.CompletionException;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeoutException;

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
            () -> new HandoverResult(Status.CONFIRMED),
            () -> new HandoverResult(Status.PENDING))
        .handle(
            (result, failure) -> {
              if (failure == null) {
                return result;
              }
              Throwable cause =
                  failure instanceof CompletionException ? failure.getCause() : failure;
              if (cause instanceof TimeoutException) {
                throw new CompletionException(cause);
              }
              return new HandoverResult(Status.ERROR);
            });
  }
}
