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

  @Override
  public CompletionStage<QualificationResult> verify(
      QualificationRole role, String partnerCode, String qualificationCode) {
    if (!"ECHO-PARTNER".equals(partnerCode)
        || qualificationCode == null
        || !qualificationCode.matches("[A-Za-z0-9_-]{1,40}")
        || (role == QualificationRole.SUPERVISOR && !"ROLE_ADMISSION".equals(qualificationCode))) {
      return java.util.concurrent.CompletableFuture.completedFuture(new QualificationResult(false));
    }
    return verify(role);
  }
}
