package org.c20.echo.integrations;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.concurrent.CompletableFuture;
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
                simulatedSubject(),
                settings.identityRole(),
                settings.identityAgeCategory(),
                AuthenticationResult.syntheticBirthDate(settings.identityAgeCategory()),
                "SimulatedGiven",
                "SimulatedFamily",
                settings.identityRole() == Role.HELPER ? "0000000000" : null),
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

  @Override
  public CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization(
      String subjectReference) {
    // The access service passes the digest bound to its single-use pending challenge.
    // Match only the configured synthetic minor; no real parental identity is verified.
    if (!subjectDigest(simulatedSubject()).equals(subjectReference)
        || settings.identityAuthentication() != MockExternalServicesFactory.Outcome.SUCCESS
        || settings.identityAgeCategory() != AgeCategory.MINOR) {
      return CompletableFuture.completedFuture(new ParentalAuthorizationResult(false));
    }
    return verifyParentalAuthorization();
  }

  private static String subjectDigest(String subject) {
    try {
      return HexFormat.of()
          .formatHex(
              MessageDigest.getInstance("SHA-256")
                  .digest(subject.getBytes(StandardCharsets.UTF_8)));
    } catch (NoSuchAlgorithmException exception) {
      throw new IllegalStateException("Synthetic identity digest is unavailable", exception);
    }
  }

  private String simulatedSubject() {
    if (settings.identityRole() == Role.CALLER) {
      return "simulated-subject";
    }
    return "simulated-subject:"
        + settings.identityRole().name()
        + ":"
        + settings.identityAgeCategory().name();
  }
}
