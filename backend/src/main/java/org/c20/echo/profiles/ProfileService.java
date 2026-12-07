package org.c20.echo.profiles;

import java.nio.charset.StandardCharsets;
import java.time.LocalDate;
import java.util.UUID;
import org.c20.echo.access.Account;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class ProfileService {
  private final AccountRepository accounts;
  private final ProfileRepository profiles;
  private final AuthenticatedEncryptionService encryption;

  public ProfileService(
      AccountRepository accounts,
      ProfileRepository profiles,
      ObjectProvider<AuthenticatedEncryptionService> encryption) {
    this.accounts = accounts;
    this.profiles = profiles;
    this.encryption = encryption.getIfAvailable();
  }

  @Transactional
  public Profile readOwn() {
    UUID id = requireOwner();
    Account account = accounts.findById(id).orElseThrow(ProfileService::notFound);
    if (encryption == null) {
      throw new IllegalStateException("Profile decryption is unavailable");
    }
    String[] identity =
        new String(
                encryption.decryptForOwner(
                    account.identityEnvelope(),
                    id.toString(),
                    account.getIdentityDigest(),
                    Purpose.IDENTITY),
                StandardCharsets.UTF_8)
            .split("\\n", -1);
    if (identity.length < 6) {
      throw new IllegalStateException("Certified profile data is invalid");
    }
    ProfileEntity profile =
        profiles
            .findByAccountIdAndDeletedAtIsNull(id)
            .orElseGet(() -> profiles.save(new ProfileEntity(id, defaultNickname(identity), "it")));
    return new Profile(
        profile.getDisplayNickname(),
        account.getAgeCategory(),
        profile.getLocale(),
        identity[4],
        identity[5],
        LocalDate.parse(identity[1]));
  }

  @Transactional
  public Profile updateOwn(ProfileUpdate update) {
    UUID id = requireOwner();
    if (update == null || (update.displayNickname() == null && update.locale() == null)) {
      throw new IllegalArgumentException("At least one editable profile field is required");
    }
    if (update.displayNickname() != null
        && (update.displayNickname().isBlank() || update.displayNickname().length() > 40)) {
      throw new IllegalArgumentException("Nickname is invalid");
    }
    if (update.locale() != null
        && (update.locale().length() < 2 || update.locale().length() > 20)) {
      throw new IllegalArgumentException("Locale is invalid");
    }
    ProfileEntity profile =
        profiles
            .findByAccountIdAndDeletedAtIsNull(id)
            .orElseGet(
                () -> {
                  readOwn();
                  return profiles
                      .findByAccountIdAndDeletedAtIsNull(id)
                      .orElseThrow(ProfileService::notFound);
                });
    profile.update(update.displayNickname(), update.locale());
    return readOwn();
  }

  private static String defaultNickname(String[] identity) {
    String name = identity[4] == null || identity[4].isBlank() ? "Utente" : identity[4];
    return name.substring(0, Math.min(40, name.length()));
  }

  public static UUID requireOwner() {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (principal.accountId() == null || !"ORDINARY".equals(principal.mode())) {
      throw new AccessDeniedException("A registered profile owner is required");
    }
    return principal.accountId();
  }

  static RuntimeException notFound() {
    return new IllegalArgumentException("Profile not found");
  }

  public record Profile(
      String displayNickname,
      String ageCategory,
      String locale,
      String givenName,
      String familyName,
      LocalDate birthDate) {}

  public record ProfileUpdate(String displayNickname, String locale) {}
}
