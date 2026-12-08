package org.c20.echo.independent;

import static org.c20.echo.integrations.IdentityProvider.Role.*;
import static org.junit.jupiter.api.Assertions.*;

import org.c20.echo.helpers.HelperManagementService;
import org.c20.echo.helpers.HelperManagementService.EligibilityCriteria;
import org.junit.jupiter.api.*;

class HelperAvailabilityTest extends ProfileTestFixture {
  @Test
  @DisplayName("IV_17_8adc0fce51972504: persistent availability and authoritative eligibility")
  void availability() throws Exception {
    var h = login(HELPER);
    var s = login(SUPERVISOR);
    expect(request(h, "PUT", AVAIL, SLOT), 200, "MONDAY");
    var stored = request(h, "GET", AVAIL, null);
    expect(stored, 200, "11:00");
    assertEquals(1, count("helper_availability"));
    expect(request(h, "PUT", AVAIL, SLOT.replace("13:00", "10:00")), 400, "INVALID_REQUEST");
    assertEquals(stored.body(), request(h, "GET", AVAIL, null).body());
    assign(s, h, assignment("A", true));
    result(verifyA(s, h), 200, "VERIFIED");
    var service = context.getBean(HelperManagementService.class);
    assertTrue(
        service.findEligibleHelpers(new EligibilityCriteria("A", true, NOW)).contains(h.id()));
    assertTrue(service.findEligibleHelpers(new EligibilityCriteria("B", true, NOW)).isEmpty());
    assertTrue(
        service
            .findEligibleHelpers(new EligibilityCriteria("A", true, NOW.plusSeconds(7200)))
            .isEmpty());
  }
}
