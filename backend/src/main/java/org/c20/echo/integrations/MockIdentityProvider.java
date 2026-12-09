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
  private static final String DEMO_MINOR_SUBJECT = "echo-demo:caller-minor";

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
    String subject;
    Role role;
    AgeCategory age;
    switch (identity) {
      case "CALLER_ADULT" -> {
        subject = "echo-demo:caller-adult";
        role = Role.CALLER;
        age = AgeCategory.ADULT;
      }
      case "CALLER_MINOR" -> {
        subject = DEMO_MINOR_SUBJECT;
        role = Role.CALLER;
        age = AgeCategory.MINOR;
      }
      case "HELPER_ADULT" -> {
        subject = "echo-demo:helper-adult";
        role = Role.HELPER;
        age = AgeCategory.ADULT;
      }
      case "SUPERVISOR_ADULT" -> {
        subject = "echo-demo:supervisor-adult";
        role = Role.SUPERVISOR;
        age = AgeCategory.ADULT;
      }
      case "SUPERVISOR_ADULT_2" -> {
        subject = "echo-demo:supervisor-adult-2";
        role = Role.SUPERVISOR;
        age = AgeCategory.ADULT;
      }
      default -> {
        return IdentityProvider.super.authenticateDemo(identity);
      }
    }
    return MockExternalServicesFactory.simulate(
        settings,
        scheduler,
        inFlight,
        settings.identityAuthentication(),
        () ->
            new AuthenticationResult(
                true,
                subject,
                role,
                age,
                AuthenticationResult.syntheticBirthDate(age),
                "SimulatedGiven",
                "SimulatedFamily",
                role == Role.HELPER ? "0000000000" : null),
        () -> new AuthenticationResult(false, "", role, age, null));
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
        demoIdentitiesEnabled && subjectDigest(DEMO_MINOR_SUBJECT).equals(subjectReference);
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
