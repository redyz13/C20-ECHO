package org.c20.echo.integrations;

import java.time.LocalDate;
import java.util.concurrent.CompletionStage;

public interface IdentityProvider {
  CompletionStage<AuthenticationResult> authenticate();

  CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization();

  default CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization(
      String subjectReference) {
    return verifyParentalAuthorization();
  }

  enum Role {
    CALLER,
    HELPER,
    SUPERVISOR
  }

  enum AgeCategory {
    UNDER_14,
    MINOR,
    ADULT
  }

  record AuthenticationResult(
      boolean authenticated,
      String subjectReference,
      Role role,
      AgeCategory ageCategory,
      LocalDate dateOfBirth,
      String givenName,
      String familyName) {
    public AuthenticationResult(
        boolean authenticated,
        String subjectReference,
        Role role,
        AgeCategory ageCategory,
        LocalDate dateOfBirth) {
      this(authenticated, subjectReference, role, ageCategory, dateOfBirth, null, null);
    }

    public AuthenticationResult(
        boolean authenticated, String subjectReference, Role role, AgeCategory ageCategory) {
      this(authenticated, subjectReference, role, ageCategory, syntheticBirthDate(ageCategory));
    }

    static LocalDate syntheticBirthDate(AgeCategory ageCategory) {
      if (ageCategory == null) {
        return null;
      }
      return switch (ageCategory) {
        case UNDER_14 -> LocalDate.of(2015, 5, 15);
        case MINOR -> LocalDate.of(2010, 6, 10);
        case ADULT -> LocalDate.of(2002, 1, 1);
      };
    }
  }

  record ParentalAuthorizationResult(boolean authorized) {}
}
