package org.c20.echo.integrations;

import org.c20.echo.integrations.IdentityProvider.AgeCategory;
import org.c20.echo.integrations.IdentityProvider.AuthenticationResult;
import org.c20.echo.integrations.IdentityProvider.Role;

public enum DemoIdentity {
  CALLER_ADULT("caller-adult", Role.CALLER, AgeCategory.ADULT, "Caller adulto 1"),
  CALLER_ADULT_2("caller-adult-2", Role.CALLER, AgeCategory.ADULT, "Caller adulto 2"),
  CALLER_MINOR("caller-minor", Role.CALLER, AgeCategory.MINOR, "Caller minorenne 1"),
  CALLER_MINOR_2("caller-minor-2", Role.CALLER, AgeCategory.MINOR, "Caller minorenne 2"),
  HELPER_ADULT("helper-adult", Role.HELPER, AgeCategory.ADULT, "Helper Ansia e Solitudine"),
  HELPER_ADULT_2("helper-adult-2", Role.HELPER, AgeCategory.ADULT, "Helper Ansia adulti"),
  HELPER_ADULT_3("helper-adult-3", Role.HELPER, AgeCategory.ADULT, "Helper Solitudine"),
  SUPERVISOR_ADULT("supervisor-adult", Role.SUPERVISOR, AgeCategory.ADULT, "Supervisor 1"),
  SUPERVISOR_ADULT_2("supervisor-adult-2", Role.SUPERVISOR, AgeCategory.ADULT, "Supervisor 2");

  private final String code;
  private final Role role;
  private final AgeCategory age;
  private final String label;

  DemoIdentity(String code, Role role, AgeCategory age, String label) {
    this.code = code;
    this.role = role;
    this.age = age;
    this.label = label;
  }

  public String label() {
    return label;
  }

  public AuthenticationResult identity() {
    return new AuthenticationResult(
        true,
        "echo-demo:" + code,
        role,
        age,
        AuthenticationResult.syntheticBirthDate(age),
        "Demo",
        label,
        role == Role.HELPER ? "0000000000" : null);
  }
}
