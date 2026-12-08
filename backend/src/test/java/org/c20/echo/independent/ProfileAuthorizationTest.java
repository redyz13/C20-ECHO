package org.c20.echo.independent;

import static org.c20.echo.independent.AccessPrivacyTest.send;
import static org.c20.echo.integrations.IdentityProvider.Role.*;
import static org.junit.jupiter.api.Assertions.*;

import java.util.List;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.config.SecurityConfiguration.SessionPrincipal;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.junit.jupiter.api.*;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

class ProfileAuthorizationTest extends ProfileTestFixture {
  @Test
  @DisplayName("IV_17_205f279d6027f451 IV_17_190421c54d9576bb: owner profiles and certified fields")
  void ownerProfiles() throws Exception {
    var caller = login(CALLER);
    expect(request(caller, "GET", PROFILE, null), 200, "givenName");
    expect(
        request(caller, "PATCH", PROFILE, "{\"displayNickname\":\"CallerOnly\"}"),
        200,
        "CallerOnly");
    var callerRow = jdbc.queryForMap("SELECT * FROM echo.profiles WHERE account_id=?", caller.id());
    var callerAccount =
        context.getBean(AccountRepository.class).findById(caller.id()).orElseThrow();
    assertNull(callerAccount.getEntityCode());
    expect(send(http, root, "GET", PROFILE, null, null, null), 401, "AUTHENTICATION_REQUIRED");
    for (var selected :
        new org.c20.echo.integrations.IdentityProvider.Role[] {HELPER, SUPERVISOR}) {
      var actor = login(selected);
      String nickname = selected.name() + "Only";
      expect(
          request(actor, "PATCH", PROFILE, "{\"displayNickname\":\"" + nickname + "\"}"),
          200,
          nickname);
      var own = request(actor, "GET", PROFILE, null);
      expect(own, 200, nickname);
      assertFalse(own.body().contains("CallerOnly"));
      // Owner selection is not an allowed operation on the /me endpoint.
      var actorRow = jdbc.queryForMap("SELECT * FROM echo.profiles WHERE account_id=?", actor.id());
      String foreign = PROFILE + "?accountId=" + caller.id();
      var cross = request(actor, "GET", foreign, null);
      result(cross, 403, "ACCESS_DENIED");
      assertFalse(cross.body().contains("CallerOnly"));
      result(
          request(actor, "PATCH", foreign, "{\"displayNickname\":\"OtherOwn\"}"),
          403,
          "ACCESS_DENIED");
      result(request(actor, "DELETE", foreign, null), 403, "ACCESS_DENIED");
      assertEquals(
          callerRow,
          jdbc.queryForMap("SELECT * FROM echo.profiles WHERE account_id=?", caller.id()));
      assertEquals(
          actorRow, jdbc.queryForMap("SELECT * FROM echo.profiles WHERE account_id=?", actor.id()));
      assertEquals(json(own), json(request(actor, "GET", PROFILE, null)));
      // Exercise the real lower-level owner guard, using the session actually created by HTTP
      // login.
      var session =
          context
              .getBean(AuthenticatedSessionRepository.class)
              .findAllByAccountIdAndRevokedAtIsNull(actor.id())
              .getFirst();
      var saved = SecurityContextHolder.getContext();
      var principal =
          new SessionPrincipal(
              session.getAccountId(), session.getId(), session.getRole(), session.getMode());
      var security = SecurityContextHolder.createEmptyContext();
      security.setAuthentication(
          new UsernamePasswordAuthenticationToken(
              principal, null, List.of(new SimpleGrantedAuthority("ROLE_" + session.getRole()))));
      SecurityContextHolder.setContext(security);
      try {
        var encryption = context.getBean(AuthenticatedEncryptionService.class);
        assertThrows(
            AccessDeniedException.class,
            () ->
                encryption.decryptForOwner(
                    callerAccount.identityEnvelope(),
                    caller.id().toString(),
                    callerAccount.getIdentityDigest(),
                    Purpose.IDENTITY));
      } finally {
        SecurityContextHolder.setContext(saved);
      }
    }
    expect(request(caller, "GET", PROFILE, null), 200, "CallerOnly");
    var original = json(request(caller, "GET", PROFILE, null));
    expect(
        request(caller, "PATCH", PROFILE, "{\"displayNickname\":\"Updated\",\"locale\":\"en\"}"),
        200,
        "Updated");
    var edited = json(request(caller, "GET", PROFILE, null));
    assertEquals("en", edited.get("locale").asText());
    assertEquals("Updated", edited.get("displayNickname").asText());
    var rejected = request(caller, "PATCH", PROFILE, "{\"givenName\":\"Unauthorized\"}");
    assertTrue(rejected.statusCode() >= 400);
    var after = json(request(caller, "GET", PROFILE, null));
    assertEquals(edited, after);
    assertEquals(original.get("givenName"), after.get("givenName"));
    assertEquals(original.get("birthDate"), after.get("birthDate"));
  }
}
