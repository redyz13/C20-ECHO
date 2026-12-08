package org.c20.echo.independent;

import static org.c20.echo.integrations.IdentityProvider.Role.*;
import static org.junit.jupiter.api.Assertions.*;

import java.sql.Timestamp;
import java.util.UUID;
import org.c20.echo.profiles.AccountDeletionService;
import org.junit.jupiter.api.*;

class AccountDeletionRetentionTest extends ProfileTestFixture {
  @Test
  @DisplayName(
      "IV_17_03cd7170afbc59c5 IV_17_7e407c2ff81a3cb3: account deletion and pseudonymized retention")
  void deletion() throws Exception {
    var h = login(HELPER);
    var s = login(SUPERVISOR);
    expect(request(h, "GET", PROFILE, null), 200, "givenName");
    expect(request(h, "PATCH", PROFILE, "{\"displayNickname\":\"DeleteMe\"}"), 200, "DeleteMe");
    assign(s, h, assignment("A", true));
    expect(request(h, "PUT", AVAIL, SLOT), 200, "MONDAY");
    expect(request(s, "GET", "/helpers/" + h.id() + "/contact", null), 200, "phoneNumber");
    var original = jdbc.queryForMap("SELECT * FROM echo.accounts WHERE id=?", h.id());
    int audits = count("audit_events");
    assertTrue(audits > 0);
    expect(request(h, "DELETE", PROFILE, null), 202, "ACCEPTED");
    assertEquals(401, request(h, "GET", PROFILE, null).statusCode());
    var deleted = jdbc.queryForMap("SELECT * FROM echo.accounts WHERE id=?", h.id());
    assertEquals("DELETED", deleted.get("role"));
    assertEquals("", deleted.get("identity_ciphertext"));
    assertEquals("", deleted.get("consent_ciphertext"));
    assertNotEquals(original.get("identity_digest"), deleted.get("identity_digest"));
    assertNull(deleted.get("entity_code"));
    assertEquals(0, count("helper_qualifications"));
    assertEquals(0, count("helper_availability"));
    assertEquals(0, count("notifications"));
    assertEquals(1, count("authenticated_sessions"));
    assertEquals(
        "Utente eliminato",
        jdbc.queryForObject(
            "SELECT display_nickname FROM echo.profiles WHERE account_id=?", String.class, h.id()));
    assertEquals(audits, count("audit_events"));
    assertEquals(
        0,
        jdbc.queryForObject(
            "SELECT count(*) FROM echo.audit_events WHERE actor_reference=?",
            Integer.class,
            h.id().toString()));
  }

  @Test
  @DisplayName("IV_17_171bc07eb689b2ae: configured audit expiry at a fixed clock")
  void retention() {
    UUID old = UUID.randomUUID();
    UUID recent = UUID.randomUUID();
    for (var entry :
        java.util.Map.of(old, NOW.minusSeconds(86401), recent, NOW.minusSeconds(86399))
            .entrySet()) {
      jdbc.update(
          "INSERT INTO echo.audit_events VALUES (?,?,?,?,?,?)",
          entry.getKey(),
          "a".repeat(64),
          "QUALIFICATION_READ",
          "HELPER",
          UUID.randomUUID(),
          Timestamp.from(entry.getValue()));
    }
    assertEquals(1, context.getBean(AccountDeletionService.class).purgeExpired());
    assertEquals(recent, jdbc.queryForObject("SELECT id FROM echo.audit_events", UUID.class));
  }
}
