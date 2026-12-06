package org.c20.echo.profiles;

import java.util.Optional;
import java.util.Set;
import org.c20.echo.integrations.IdentityProvider;

public interface MinimumProfileDataProvider {
  Optional<MinimumProfile> findForActor(String actorReference);

  record MinimumProfile(
      String displayNickname,
      IdentityProvider.AgeCategory ageCategory,
      Set<IdentityProvider.Role> roles) {
    public MinimumProfile {
      roles = Set.copyOf(roles);
    }
  }
}
