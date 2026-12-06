package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;

public interface IdentityProvider {
  CompletionStage<AuthenticationResult> authenticate();

  CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization();

  enum Role {
    CALLER,
    HELPER,
    SUPERVISOR
  }

  enum AgeCategory {
    MINOR,
    ADULT
  }

  record AuthenticationResult(
      boolean authenticated, String subjectReference, Role role, AgeCategory ageCategory) {}

  record ParentalAuthorizationResult(boolean authorized) {}
}
