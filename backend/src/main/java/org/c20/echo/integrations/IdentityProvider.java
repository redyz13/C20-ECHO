package org.c20.echo.integrations;

import java.time.LocalDate;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;

public interface IdentityProvider {
  CompletionStage<AuthenticationResult> authenticate();

  default boolean supportsDemoIdentities() {
    return false;
  }

  default CompletionStage<AuthenticationResult> authenticateDemo(String identity) {
    return CompletableFuture.completedFuture(new AuthenticationResult(false, "", null, null));
  }

  CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization();

  // A provider that has not implemented subject-bound verification must not authorize it.
  default CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization(
      String subjectReference) {
    return CompletableFuture.completedFuture(new ParentalAuthorizationResult(false));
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
      String familyName,
      String phoneNumber) {
    public AuthenticationResult(
        boolean authenticated,
        String subjectReference,
        Role role,
        AgeCategory ageCategory,
        LocalDate dateOfBirth,
        String givenName,
        String familyName) {
      this(
          authenticated,
          subjectReference,
          role,
          ageCategory,
          dateOfBirth,
          givenName,
          familyName,
          null);
    }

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
