package org.c20.echo.access;

import java.time.Clock;
import java.time.LocalDate;
import java.time.Period;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.PartnerQualificationProvider;
import org.springframework.stereotype.Service;

@Service
public class VerifiedIdentityService {
  private final IdentityProvider identityProvider;
  private final PartnerQualificationProvider qualificationProvider;
  private final Clock clock;

  public VerifiedIdentityService(ExternalServicesFactory services, Clock clock) {
    identityProvider = services.identityProvider();
    qualificationProvider = services.partnerQualificationProvider();
    this.clock = clock;
  }

  public CompletionStage<VerifiedIdentity> authenticate() {
    return authenticate(null);
  }

  public boolean supportsDemoIdentities() {
    return identityProvider.supportsDemoIdentities();
  }

  public CompletionStage<VerifiedIdentity> authenticate(String demoIdentity) {
    CompletionStage<IdentityProvider.AuthenticationResult> authentication =
        demoIdentity == null
            ? identityProvider.authenticate()
            : identityProvider.authenticateDemo(demoIdentity);
    return authentication
        .thenApply(
            result -> {
              if (result == null || !result.authenticated()) {
                return null;
              }
              if (!validIdentityText(result.subjectReference())
                  || !validIdentityText(result.givenName())
                  || !validIdentityText(result.familyName())
                  || result.role() == null
                  || result.dateOfBirth() == null
                  || result.dateOfBirth().isAfter(LocalDate.now(clock))) {
                throw new ProviderVerificationException();
              }
              int age = Period.between(result.dateOfBirth(), LocalDate.now(clock)).getYears();
              IdentityProvider.AgeCategory verifiedCategory =
                  age < 14
                      ? IdentityProvider.AgeCategory.UNDER_14
                      : age < 18
                          ? IdentityProvider.AgeCategory.MINOR
                          : IdentityProvider.AgeCategory.ADULT;
              if (verifiedCategory != result.ageCategory()) {
                throw new ProviderVerificationException();
              }
              return new VerifiedIdentity(
                  result.subjectReference(),
                  result.role(),
                  verifiedCategory,
                  result.dateOfBirth(),
                  result.givenName(),
                  result.familyName(),
                  result.role() == IdentityProvider.Role.HELPER
                          && result.phoneNumber() != null
                          && result.phoneNumber().matches("[0-9+]{1,20}")
                      ? result.phoneNumber()
                      : null);
            });
  }

  public CompletionStage<Boolean> verifyParentalAuthorization() {
    return verifyParentalAuthorization("");
  }

  public CompletionStage<Boolean> verifyParentalAuthorization(String subjectReference) {
    return identityProvider
        .verifyParentalAuthorization(subjectReference)
        .thenApply(result -> result != null && result.authorized());
  }

  public CompletionStage<Boolean> verifyQualification(IdentityProvider.Role role) {
    return verifyQualification(role, null);
  }

  public CompletionStage<Boolean> verifyQualification(
      IdentityProvider.Role role, String partnerCode) {
    PartnerQualificationProvider.QualificationRole qualificationRole =
        switch (role) {
          case HELPER -> PartnerQualificationProvider.QualificationRole.HELPER;
          case SUPERVISOR -> PartnerQualificationProvider.QualificationRole.SUPERVISOR;
          case CALLER -> null;
        };
    if (qualificationRole == null) {
      return CompletableFuture.completedFuture(true);
    }
    if (partnerCode == null || partnerCode.isBlank()) {
      return CompletableFuture.completedFuture(false);
    }
    return qualificationProvider
        .verify(qualificationRole, partnerCode, "ROLE_ADMISSION")
        .thenApply(result -> result != null && result.qualified());
  }

  private static boolean validIdentityText(String value) {
    return value != null && !value.isBlank() && !value.contains("\n") && !value.contains("\r");
  }

  public record VerifiedIdentity(
      String subjectReference,
      IdentityProvider.Role role,
      IdentityProvider.AgeCategory ageCategory,
      LocalDate dateOfBirth,
      String givenName,
      String familyName,
      String phoneNumber) {
    public VerifiedIdentity(
        String subjectReference,
        IdentityProvider.Role role,
        IdentityProvider.AgeCategory ageCategory,
        LocalDate dateOfBirth,
        String givenName,
        String familyName) {
      this(subjectReference, role, ageCategory, dateOfBirth, givenName, familyName, null);
    }
  }

  public static final class ProviderVerificationException extends RuntimeException {
    private ProviderVerificationException() {
      super("Identity provider evidence is invalid");
    }
  }
}
