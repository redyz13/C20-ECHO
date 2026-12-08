package org.c20.echo.independent;

import static org.c20.echo.integrations.IdentityProvider.Role.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import org.c20.echo.integrations.MockExternalServicesFactory.Outcome;
import org.junit.jupiter.api.*;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class HelperQualificationManagementTest extends ProfileTestFixture {
  Actor h, s;
  String path;

  @BeforeEach
  void actors() throws Exception {
    h = login(HELPER);
    s = login(SUPERVISOR);
    path = h.quals();
    assign(s, h, assignment("B", true), assignment("A", false));
    clearInvocations(partner);
  }

  @Test
  @DisplayName("TC_3.1: Caller cannot manage Helper qualifications")
  void denyCaller() throws Exception {
    var caller = login(CALLER);
    var before = json(request(s, "GET", path, null));
    expect(
        request(caller, "PUT", path, "{\"items\":[" + assignment("A", true) + "]}"),
        403,
        "ACCESS_DENIED");
    assertEquals(before, json(request(s, "GET", path, null)));
  }

  @Test
  @DisplayName("TC_3.3: manual replacement persists and notifies both actors")
  void manualUpdate() throws Exception {
    int beforeH = notices(h), beforeS = notices(s);
    assign(s, h, assignment("A", true), assignment("B", false));
    assertTrue(active("A"));
    assertFalse(active("B"));
    assertEquals(2, json(request(s, "GET", path, null)).get("items").size());
    assertEquals(beforeH + 1, notices(h));
    assertEquals(beforeS + 1, notices(s));
  }

  @ParameterizedTest(name = "{0}: Partner verification outcome")
  @CsvSource({
    "TC_3.2,SUCCESS,400,INVALID_REQUEST",
    "TC_3.4,TIMEOUT,503,PROVIDER_UNAVAILABLE",
    "TC_3.5,NEGATIVE,200,NOT_VERIFIED",
    "TC_3.6,SUCCESS,200,VERIFIED"
  })
  void partnerVerification(String id, Outcome outcome, int status, String expected)
      throws Exception {
    boolean missing = id.equals("TC_3.2");
    if (missing) jdbc.update("UPDATE echo.accounts SET entity_code=NULL WHERE id=?", h.id());
    // Seed a real profile and a valid availability interval before the verification attempt.
    expect(
        request(h, "PATCH", PROFILE, "{\"displayNickname\":\"StableHelper\"}"),
        200,
        "StableHelper");
    expect(request(h, "PUT", AVAIL, SLOT), 200, "MONDAY");
    var beforeQualifications =
        jdbc.queryForList(
            "SELECT * FROM echo.helper_qualifications WHERE helper_id=? ORDER BY qualification_code",
            h.id());
    var beforeProfile = jdbc.queryForMap("SELECT * FROM echo.profiles WHERE account_id=?", h.id());
    var beforeAvailability =
        jdbc.queryForList(
            "SELECT * FROM echo.helper_availability WHERE helper_id=? ORDER BY id", h.id());
    assertEquals(2, beforeQualifications.size());
    assertEquals(1, beforeAvailability.size());
    partnerOutcome = outcome;
    int beforeH = notices(h), beforeS = notices(s);
    result(verifyA(s, h), status, expected);
    assertEquals(id.equals("TC_3.6"), active("A"));
    assertTrue(active("B"));
    if (!id.equals("TC_3.6")) {
      assertEquals(
          beforeQualifications,
          jdbc.queryForList(
              "SELECT * FROM echo.helper_qualifications WHERE helper_id=? ORDER BY qualification_code",
              h.id()));
    }
    assertEquals(
        beforeProfile, jdbc.queryForMap("SELECT * FROM echo.profiles WHERE account_id=?", h.id()));
    assertEquals(
        beforeAvailability,
        jdbc.queryForList(
            "SELECT * FROM echo.helper_availability WHERE helper_id=? ORDER BY id", h.id()));
    if (!missing) {
      assertEquals(
          id.equals("TC_3.4") ? "ERROR" : expected,
          jdbc.queryForObject(
              "SELECT result_status FROM echo.partner_verification_results WHERE helper_id=? AND qualification_code=?",
              String.class,
              h.id(),
              "A"));
    } else {
      assertEquals(0, count("partner_verification_results"));
    }
    assertEquals(beforeH + (missing ? 0 : 1), notices(h));
    assertEquals(beforeS + (missing ? 0 : 1), notices(s));
    verify(partner, times(missing ? 0 : 1)).verify(any(), eq("ECHO-PARTNER"), eq("A"));
  }

  int notices(Actor a) {
    return jdbc.queryForObject(
        "SELECT count(*) FROM echo.notifications WHERE recipient_id=? AND notification_type='QUALIFICATION_UPDATE'",
        Integer.class,
        a.id().toString());
  }

  boolean active(String code) {
    return jdbc.queryForObject(
        "SELECT active FROM echo.helper_qualifications WHERE helper_id=? AND qualification_code=?",
        Boolean.class,
        h.id(),
        code);
  }
}
