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
  private final boolean demoIdentitiesEnabled;

  MockIdentityProvider(
      MockExternalServicesFactory.SimulationSettings settings,
      ScheduledExecutorService scheduler,
      Semaphore inFlight,
      boolean demoIdentitiesEnabled) {
    this.settings = settings;
    this.scheduler = scheduler;
    this.inFlight = inFlight;
    this.demoIdentitiesEnabled = demoIdentitiesEnabled;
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
  public boolean supportsDemoIdentities() {
    return demoIdentitiesEnabled;
  }

  @Override
  public CompletionStage<AuthenticationResult> authenticateDemo(String identity) {
    if (!demoIdentitiesEnabled || identity == null) {
      return IdentityProvider.super.authenticateDemo(identity);
    }
    AuthenticationResult demo;
    try {
      demo = DemoIdentity.valueOf(identity).identity();
    } catch (IllegalArgumentException unknown) {
      return IdentityProvider.super.authenticateDemo(identity);
    }
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        settings.identityAuthentication(),
        () -> demo,
        () -> new AuthenticationResult(false, "", demo.role(), demo.ageCategory(), null));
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
    // Match only a configured or enabled demo minor; no real parental identity is verified.
    boolean configuredMinor =
        settings.identityAgeCategory() == AgeCategory.MINOR
            && subjectDigest(simulatedSubject()).equals(subjectReference);
    boolean demoMinor =
        demoIdentitiesEnabled
            && java.util.Arrays.stream(DemoIdentity.values())
                .map(DemoIdentity::identity)
                .anyMatch(
                    demo ->
                        demo.ageCategory() == AgeCategory.MINOR
                            && subjectDigest(demo.subjectReference()).equals(subjectReference));
    if ((!configuredMinor && !demoMinor)
        || settings.identityAuthentication() != MockExternalServicesFactory.Outcome.SUCCESS) {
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
