package org.c20.echo.demo;

import static org.c20.echo.integrations.DemoIdentity.*;

import java.nio.charset.StandardCharsets;
import java.sql.Timestamp;
import java.time.DayOfWeek;
import java.time.Instant;
import java.util.EnumMap;
import java.util.Map;
import java.util.UUID;
import org.c20.echo.access.AccessService;
import org.c20.echo.integrations.DemoIdentity;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
@ConditionalOnProperty(prefix = "echo.demo", name = "seed", havingValue = "true")
class DemoData implements ApplicationRunner {
  private static final String PARTNER = "ECHO-PARTNER";
  private static final Instant FIXTURE_TIME = Instant.parse("2026-01-15T10:00:00Z");
  private final JdbcTemplate db;
  private final AuthenticatedEncryptionService encryption;
  private final boolean simulatedIdentities;

  DemoData(
      JdbcTemplate db,
      AuthenticatedEncryptionService encryption,
      @Value("${echo.simulation.demo-identities-enabled:false}") boolean simulatedIdentities) {
    this.db = db;
    this.encryption = encryption;
    this.simulatedIdentities = simulatedIdentities;
  }

  @Override
  @Transactional
  public void run(ApplicationArguments arguments) {
    if (!simulatedIdentities)
      throw new IllegalStateException("Demo seed requires simulated identities");
    db.queryForList("SELECT pg_advisory_xact_lock(318402604)");
    Map<DemoIdentity, UUID> accounts = new EnumMap<>(DemoIdentity.class);
    for (DemoIdentity identity : DemoIdentity.values()) {
      UUID account = createAccount(identity);
      if (account != null) accounts.put(identity, account);
    }
    prepareHelper(accounts.get(HELPER_ADULT), "ANXIETY", true, 0);
    prepareHelper(accounts.get(HELPER_ADULT), "LONELINESS", true, 0);
    prepareHelper(accounts.get(HELPER_ADULT_2), "ANXIETY", false, 0);
    prepareHelper(accounts.get(HELPER_ADULT_3), "LONELINESS", true, 7);

    UUID first = accounts.get(CALLER_ADULT);
    UUID second = accounts.get(CALLER_ADULT_2);
    UUID helper = accounts.get(HELPER_ADULT);
    UUID adultHelper = accounts.get(HELPER_ADULT_2);
    history("first", first, helper, 5, "NONE", 0);
    history("second", second, helper, 4, "TECHNICAL_PROBLEM", 1);
    history("third", first, helper, 3, "NON_AGREED_DISCONNECTION", 2);
    history("fourth", second, helper, 3, "NON_AGREED_DISCONNECTION", 3);
    history("fifth", first, adultHelper, 2, "NON_AGREED_DISCONNECTION", 4);
    history("sixth", second, adultHelper, 2, "NON_AGREED_DISCONNECTION", 5);
    history("seventh", first, adultHelper, 2, "NON_AGREED_DISCONNECTION", 6);
    exampleReport(second, helper);
    exampleAlert(adultHelper, accounts.get(SUPERVISOR_ADULT));
  }

  private UUID createAccount(DemoIdentity user) {
    var identity = user.identity();
    String digest = AccessService.digest(identity.subjectReference());
    UUID account = id("account:" + user.name());
    var existing =
        db.queryForList(
            """
        SELECT id FROM echo.accounts WHERE identity_digest = ? AND role = ?
        """,
            UUID.class,
            digest,
            identity.role().name());
    if (!existing.isEmpty()) return existing.getFirst();

    String certified =
        String.join(
            "\n",
            identity.subjectReference(),
            identity.dateOfBirth().toString(),
            identity.role().name(),
            identity.ageCategory().name(),
            identity.givenName(),
            identity.familyName(),
            identity.phoneNumber() == null ? "" : identity.phoneNumber());
    var protectedIdentity =
        encryption.encrypt(digest, Purpose.IDENTITY, certified.getBytes(StandardCharsets.UTF_8));
    var consent =
        encryption.encrypt(
            digest,
            Purpose.PROFILE,
            ("ACCEPTED\n" + AccessService.NOTICE_VERSION + "\n" + FIXTURE_TIME)
                .getBytes(StandardCharsets.UTF_8));
    int created =
        db.update(
            """
        INSERT INTO echo.accounts
          (id, identity_digest, role, age_category, identity_format, identity_key_version,
           identity_nonce, identity_ciphertext, consent_format, consent_key_version,
           consent_nonce, consent_ciphertext, created_at, entity_code)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT DO NOTHING
        """,
            account,
            digest,
            identity.role().name(),
            identity.ageCategory().name(),
            protectedIdentity.formatVersion(),
            protectedIdentity.keyVersion(),
            protectedIdentity.nonce(),
            protectedIdentity.ciphertext(),
            consent.formatVersion(),
            consent.keyVersion(),
            consent.nonce(),
            consent.ciphertext(),
            time(0),
            "CALLER".equals(identity.role().name()) ? null : PARTNER);
    if (created == 0) return null;
    db.update(
        """
        INSERT INTO echo.profiles (account_id, display_nickname, locale) VALUES (?, ?, 'it')
        ON CONFLICT DO NOTHING
        """,
        account,
        user.label());
    return account;
  }

  private void prepareHelper(UUID helper, String category, boolean minor, int startHour) {
    if (helper == null) return;
    db.update(
        """
        INSERT INTO echo.helper_qualifications
          (id, helper_id, qualification_code, active, partner_verified, accepts_minor_callers, updated_at)
        VALUES (?, ?, ?, TRUE, TRUE, ?, ?) ON CONFLICT DO NOTHING
        """,
        id("qualification:" + helper + ":" + category),
        helper,
        category,
        minor,
        time(0));
    if (db.queryForObject(
            "SELECT COUNT(*) FROM echo.helper_availability WHERE helper_id = ?",
            Integer.class,
            helper)
        != 0) {
      return;
    }
    for (DayOfWeek day : DayOfWeek.values()) {
      db.update(
          """
          INSERT INTO echo.helper_availability (id, helper_id, day_of_week, start_time, end_time, time_zone)
          VALUES (?, ?, ?, CAST(? AS TIME), TIME '23:59:59', 'Europe/Rome') ON CONFLICT DO NOTHING
          """,
          id("slot:" + helper + ":" + day),
          helper,
          day.name(),
          "%02d:00:00".formatted(startHour));
    }
  }

  private void history(
      String label, UUID caller, UUID helper, int rating, String issue, int number) {
    if (caller == null || helper == null) return;
    UUID request = id("request:" + label);
    UUID session = id("session:" + label);
    long start = 1800L * number;
    int inserted =
        db.update(
            """
        INSERT INTO echo.listening_requests
          (id, caller_reference, caller_account_id, caller_mode, caller_is_minor, desired_channel,
           status, assigned_helper_id, session_id, created_at, updated_at, overall_deadline, caller_last_seen_at)
        VALUES (?, ?, ?, 'ORDINARY', FALSE, 'CHAT', 'COMPLETED', ?, ?, ?, ?, ?, ?)
        ON CONFLICT DO NOTHING
        """,
            request,
            caller.toString(),
            caller,
            helper,
            session,
            time(start),
            time(start + 300),
            time(start + 600),
            time(start));
    if (inserted == 0) return;
    db.update("INSERT INTO echo.listening_request_categories VALUES (?, 'ANXIETY')", request);
    db.update(
        """
        INSERT INTO echo.listening_sessions
          (id, request_id, caller_reference, helper_id, caller_nickname, helper_nickname,
           caller_is_minor, desired_channel, status, escalation_active, started_at, ended_at)
        VALUES (?, ?, ?, ?, 'Nuvola', 'Ginestra', FALSE, 'CHAT', 'TERMINATED', FALSE, ?, ?)
        """,
        session,
        request,
        caller.toString(),
        helper,
        time(start + 10),
        time(start + 295));
    db.update(
        """
        INSERT INTO echo.session_feedback VALUES (?, ?, ?, ?, ?, ?)
        """,
        session,
        caller,
        helper,
        rating,
        issue,
        time(start + 300));
  }

  private void exampleReport(UUID caller, UUID helper) {
    if (caller == null || helper == null) return;
    UUID escalation = id("escalation:example");
    UUID report = id("report:example");
    db.update(
        """
        INSERT INTO echo.escalations
          (id, session_id, helper_id, status, updated_at, ended_at, outcome)
        VALUES (?, ?, ?, 'RESOLVED', ?, ?, 'FALLBACK_LISTENING') ON CONFLICT DO NOTHING
        """,
        escalation,
        id("session:second"),
        helper,
        time(2030),
        time(2030));
    var protectedReport =
        encryption.encrypt(
            report.toString(),
            Purpose.FALLBACK_REPORT,
            """
        {"actionsTaken":"Ascolto e orientamento verso un servizio qualificato simulato.",
        "decisionReasons":"Dopo la verifica non è stato necessario un trasferimento urgente."}
        """
                .getBytes(StandardCharsets.UTF_8));
    db.update(
        """
        INSERT INTO echo.fallback_reports
          (id, escalation_id, entity_code, recorded_at, format_version, key_version, nonce, ciphertext)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING
        """,
        report,
        escalation,
        PARTNER,
        time(2030),
        protectedReport.formatVersion(),
        protectedReport.keyVersion(),
        protectedReport.nonce(),
        protectedReport.ciphertext());
  }

  private void exampleAlert(UUID helper, UUID supervisor) {
    if (helper == null || supervisor == null) return;
    UUID alert = id("alert:example");
    db.update(
        """
        INSERT INTO echo.interruption_alerts (id, helper_id, supervisor_id, report_count, created_at)
        VALUES (?, ?, ?, 3, ?) ON CONFLICT DO NOTHING
        """,
        alert,
        helper,
        supervisor,
        time(11_200));
    db.update(
        """
        INSERT INTO echo.notifications
          (id, recipient_id, event_key, notification_type, resource_id, created_at)
        VALUES (?, ?, ?, 'SUPERVISOR_ALERT', ?, ?) ON CONFLICT DO NOTHING
        """,
        id("notification:example"),
        supervisor.toString(),
        alert,
        alert.toString(),
        time(11_200));
  }

  private static UUID id(String name) {
    return UUID.nameUUIDFromBytes(("echo-demo:" + name).getBytes(StandardCharsets.UTF_8));
  }

  private static Timestamp time(long seconds) {
    return Timestamp.from(FIXTURE_TIME.plusSeconds(seconds));
  }
}
