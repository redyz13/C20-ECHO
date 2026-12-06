package org.c20.echo.access;

import java.util.concurrent.CompletionStage;
import org.c20.echo.integrations.IdentityProvider;

public interface VerifiedIdentityService {
  CompletionStage<VerifiedIdentity> authenticate();

  CompletionStage<Boolean> verifyParentalAuthorization();

  record VerifiedIdentity(
      String subjectReference,
      IdentityProvider.Role role,
      IdentityProvider.AgeCategory ageCategory) {}
}
