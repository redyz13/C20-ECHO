package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Semaphore;

final class MockPartnerQualificationProvider implements PartnerQualificationProvider {
  private final MockExternalServicesFactory.SimulationSettings settings;
  private final ScheduledExecutorService scheduler;
  private final Semaphore inFlight;

  MockPartnerQualificationProvider(
      MockExternalServicesFactory.SimulationSettings settings,
      ScheduledExecutorService scheduler,
      Semaphore inFlight) {
    this.settings = settings;
    this.scheduler = scheduler;
    this.inFlight = inFlight;
  }

  @Override
  public CompletionStage<QualificationResult> verify(QualificationRole role) {
    MockExternalServicesFactory.Outcome outcome =
        role == QualificationRole.HELPER
            ? settings.helperQualification()
            : settings.supervisorQualification();
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        outcome,
        () -> new QualificationResult(true),
        () -> new QualificationResult(false));
  }
}
