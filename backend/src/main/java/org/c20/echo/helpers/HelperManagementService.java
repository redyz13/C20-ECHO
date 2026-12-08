package org.c20.echo.helpers;

import java.time.Clock;
import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalTime;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CompletionStage;
import org.c20.echo.access.Account;
import org.c20.echo.access.AccountRepository;
import org.c20.echo.audit.AuditService;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.PartnerQualificationProvider;
import org.c20.echo.notifications.NotificationResponse;
import org.c20.echo.notifications.NotificationService;
import org.c20.echo.profiles.ProfileEntity;
import org.c20.echo.profiles.ProfileRepository;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

@Service
public class HelperManagementService {
  private final AvailabilityRepository availability;
  private final QualificationRepository qualifications;
  private final AccountRepository accounts;
  private final ProfileRepository profiles;
  private final PartnerQualificationProvider partner;
  private final NotificationService notifications;
  private final AuditService audit;
  private final AuthenticatedEncryptionService encryption;
  private final Clock clock;
  private final JdbcTemplate jdbc;
  private final TransactionTemplate transactions;
  private final org.c20.echo.access.AuthenticatedSessionRepository sessions;

  public HelperManagementService(
      AvailabilityRepository availability,
      QualificationRepository qualifications,
      AccountRepository accounts,
      ProfileRepository profiles,
      ExternalServicesFactory services,
      NotificationService notifications,
      AuditService audit,
      ObjectProvider<AuthenticatedEncryptionService> encryption,
      Clock clock,
      JdbcTemplate jdbc,
      PlatformTransactionManager transactionManager,
      org.c20.echo.access.AuthenticatedSessionRepository sessions) {
    this.availability = availability;
    this.qualifications = qualifications;
    this.accounts = accounts;
    this.profiles = profiles;
    this.partner = services.partnerQualificationProvider();
    this.notifications = notifications;
    this.audit = audit;
    this.encryption = encryption.getIfAvailable();
    this.clock = clock;
    this.jdbc = jdbc;
    this.transactions = new TransactionTemplate(transactionManager);
    this.sessions = sessions;
  }

  @Transactional(readOnly = true)
  public HelperAvailability readOwnAvailability() {
    UUID helperId = requireHelper();
    return response(
        helperId, availability.findAllByHelperIdOrderByDayOfWeekAscStartTimeAsc(helperId));
  }

  @Transactional
  public HelperAvailability replaceOwnAvailability(List<Slot> slots) {
    UUID helperId = requireHelper();
    if (slots == null || slots.size() > 100) {
      throw new IllegalArgumentException("Availability slots are invalid");
    }
    List<Availability> replacement =
        slots.stream()
            .map(
                slot -> {
                  if (slot == null) {
                    throw new IllegalArgumentException("Availability slot is required");
                  }
                  return new Availability(
                      UUID.randomUUID(),
                      helperId,
                      DayOfWeek.valueOf(slot.dayOfWeek()),
                      LocalTime.parse(slot.startTime()),
                      LocalTime.parse(slot.endTime()),
                      slot.timeZone());
                })
            .toList();
    availability.deleteAllByHelperId(helperId);
    availability.flush();
    availability.saveAll(replacement);
    return response(helperId, replacement);
  }

  @Transactional(readOnly = true)
  public List<UUID> findEligibleHelpers(EligibilityCriteria criteria) {
    if (criteria == null || criteria.qualificationCode() == null || criteria.at() == null) {
      throw new IllegalArgumentException("Eligibility criteria are required");
    }
    validateQualificationCode(criteria.qualificationCode());
    List<UUID> qualifiedIds =
        qualifications
            .findAllByActiveTrueAndPartnerVerifiedTrueAndQualificationCode(
                criteria.qualificationCode())
            .stream()
            .filter(
                qualification ->
                    !criteria.acceptsMinorCaller() || qualification.acceptsMinorCallers())
            .map(Qualification::getHelperId)
            .distinct()
            .toList();
    return availability.findAllByHelperIdIn(qualifiedIds).stream()
        .filter(
            slot -> {
              java.time.ZonedDateTime local =
                  criteria.at().atZone(java.time.ZoneId.of(slot.getTimeZone()));
              return slot.getDayOfWeek() == local.getDayOfWeek()
                  && !local.toLocalTime().isBefore(slot.getStartTime())
                  && local.toLocalTime().isBefore(slot.getEndTime());
            })
        .map(Availability::getHelperId)
        .distinct()
        .toList();
  }

  @Transactional(readOnly = true)
  public List<HelperProfile> listHelpers() {
    Account supervisor = supervisorAccount();
    return accounts.findAll().stream()
        .filter(
            account ->
                "HELPER".equals(account.getRole())
                    && supervisor.getEntityCode() != null
                    && supervisor.getEntityCode().equals(account.getEntityCode()))
        .map(this::helperProfile)
        .toList();
  }

  @Transactional(readOnly = true)
  public HelperProfile getHelper(UUID helperId) {
    requireSupervisor();
    return helperProfile(authorizedHelper(helperId));
  }

  @Transactional
  public QualificationList getQualifications(UUID helperId) {
    requireSupervisor();
    Account helper = authorizedHelper(helperId);
    audit.record(
        AuditService.Operation.QUALIFICATION_READ,
        AuditService.ResourceType.HELPER,
        helper.getId());
    return qualificationList(helperId);
  }

  @Transactional
  public QualificationList updateQualifications(
      UUID helperId, List<QualificationAssignment> items) {
    requireSupervisor();
    Account supervisor = supervisorAccount();
    Account helper = authorizedHelper(helperId);
    verifyAffiliation(supervisor, helper);
    if (items == null || items.size() > 100) {
      throw new IllegalArgumentException("Qualification update is invalid");
    }
    for (QualificationAssignment item : items) {
      validateQualificationCode(item.code());
      jdbc.update(
          "INSERT INTO echo.qualification_proposals "
              + "(id, helper_id, qualification_code, active, accepts_minor_callers, proposed_by, proposal_status, proposed_at) "
              + "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
          UUID.randomUUID(),
          helperId,
          item.code(),
          item.active(),
          item.acceptsMinorCallers(),
          supervisor.getId(),
          item.active() ? "COMMITTED" : "REVOKED",
          java.sql.Timestamp.from(clock.instant()));
      Qualification old =
          qualifications.findByHelperIdAndQualificationCode(helperId, item.code()).orElse(null);
      qualifications.save(
          new Qualification(
              old == null ? UUID.randomUUID() : old.getId(),
              helperId,
              item.code(),
              item.active(),
              old != null && old.isPartnerVerified(),
              item.acceptsMinorCallers(),
              clock.instant()));
    }
    audit.record(
        AuditService.Operation.QUALIFICATION_UPDATE, AuditService.ResourceType.HELPER, helperId);
    notifyQualificationChange(helperId, supervisor.getId());
    return qualificationList(helperId);
  }

  public CompletionStage<QualificationVerificationOutcome> verifyQualification(
      UUID helperId, String qualificationCode) {
    requireSupervisor();
    validateQualificationCode(qualificationCode);
    Account supervisor = supervisorAccount();
    Account helper = accounts.findById(helperId).orElseThrow(MissingPartnerCodeException::new);
    if (!"HELPER".equals(helper.getRole())
        || helper.getEntityCode() == null
        || helper.getEntityCode().isBlank()) {
      throw new MissingPartnerCodeException();
    }
    verifyAffiliation(supervisor, helper);
    var principal = SecurityConfiguration.currentSession();
    var authentication =
        org.springframework.security.core.context.SecurityContextHolder.getContext()
            .getAuthentication();
    CompletionStage<PartnerQualificationProvider.QualificationResult> verification;
    try {
      verification =
          partner.verify(
              PartnerQualificationProvider.QualificationRole.HELPER,
              helper.getEntityCode(),
              qualificationCode);
    } catch (RuntimeException exception) {
      verification = java.util.concurrent.CompletableFuture.failedFuture(exception);
    }
    if (verification == null) {
      verification = java.util.concurrent.CompletableFuture.completedFuture(null);
    }
    return verification.handle(
        (result, failure) -> {
          boolean verified = failure == null && result != null && result.qualified();
          var previousContext =
              org.springframework.security.core.context.SecurityContextHolder.getContext();
          var callbackContext =
              org.springframework.security.core.context.SecurityContextHolder.createEmptyContext();
          callbackContext.setAuthentication(authentication);
          org.springframework.security.core.context.SecurityContextHolder.setContext(
              callbackContext);
          try {
            transactions.executeWithoutResult(
                status -> {
                  var session =
                      sessions
                          .findByIdAndRevokedAtIsNullAndExpiresAtAfter(
                              principal.sessionId(), clock.instant())
                          .orElseThrow(
                              () ->
                                  new org.springframework.security.access.AccessDeniedException(
                                      "Supervisor session ended"));
                  if (!session.getAccountId().equals(principal.accountId())
                      || !"SUPERVISOR".equals(session.getRole())) {
                    throw new org.springframework.security.access.AccessDeniedException(
                        "Supervisor session required");
                  }
                  Account currentSupervisor = supervisorAccount();
                  Account currentHelper = authorizedHelper(helperId);
                  verifyAffiliation(currentSupervisor, currentHelper);
                  if (!helper.getEntityCode().equals(currentHelper.getEntityCode())) {
                    throw new org.springframework.security.access.AccessDeniedException(
                        "Partner affiliation changed");
                  }
                  jdbc.update(
                      "INSERT INTO echo.partner_verification_results "
                          + "(id, helper_id, qualification_code, result_status, recorded_at) "
                          + "VALUES (?, ?, ?, ?, ?)",
                      UUID.randomUUID(),
                      helperId,
                      qualificationCode,
                      failure != null || result == null
                          ? "ERROR"
                          : verified ? "VERIFIED" : "NOT_VERIFIED",
                      java.sql.Timestamp.from(clock.instant()));
                  if (verified) {
                    Qualification previous =
                        qualifications
                            .findByHelperIdAndQualificationCode(helperId, qualificationCode)
                            .orElse(null);
                    qualifications.save(
                        new Qualification(
                            previous == null ? UUID.randomUUID() : previous.getId(),
                            helperId,
                            qualificationCode,
                            true,
                            true,
                            previous != null && previous.acceptsMinorCallers(),
                            clock.instant()));
                    audit.record(
                        AuditService.Operation.QUALIFICATION_UPDATE,
                        AuditService.ResourceType.QUALIFICATION,
                        UUID.nameUUIDFromBytes(
                            (helperId + ":" + qualificationCode)
                                .getBytes(java.nio.charset.StandardCharsets.UTF_8)));
                  }
                  notifyQualificationChange(helperId, supervisor.getId());
                });
          } finally {
            org.springframework.security.core.context.SecurityContextHolder.setContext(
                previousContext);
          }
          if (failure != null || result == null) {
            throw new ProviderUnavailableException();
          }
          return new QualificationVerificationOutcome(
              qualificationCode, verified ? "VERIFIED" : "NOT_VERIFIED");
        });
  }

  @Transactional
  public HelperContact showPhone(UUID helperId) {
    requireSupervisor();
    Account supervisor = supervisorAccount();
    Account helper = authorizedHelper(helperId);
    verifyAffiliation(supervisor, helper);
    audit.record(
        AuditService.Operation.CONTACT_DISCLOSURE, AuditService.ResourceType.HELPER, helperId);
    if (encryption == null) {
      throw new IllegalStateException("Profile decryption is unavailable");
    }
    String[] identity =
        new String(
                encryption.decryptForHandover(
                    helper.identityEnvelope(), helper.getIdentityDigest(), Purpose.IDENTITY),
                java.nio.charset.StandardCharsets.UTF_8)
            .split("\\n", -1);
    String phone = identity.length >= 7 && !identity[6].isBlank() ? identity[6] : null;
    return new HelperContact(helperId, phone);
  }

  private HelperProfile helperProfile(Account helper) {
    if (encryption == null) {
      throw new IllegalStateException("Profile decryption is unavailable");
    }
    ProfileEntity profile = profiles.findByAccountIdAndDeletedAtIsNull(helper.getId()).orElse(null);
    String[] identity =
        new String(
                encryption.decryptForHandover(
                    helper.identityEnvelope(), helper.getIdentityDigest(), Purpose.IDENTITY),
                java.nio.charset.StandardCharsets.UTF_8)
            .split("\\n", -1);
    if (identity.length < 6) {
      throw new IllegalStateException("Certified Helper data is invalid");
    }
    List<Qualification> eligible =
        qualifications.findAllByHelperIdAndActiveTrue(helper.getId()).stream()
            .filter(Qualification::isPartnerVerified)
            .toList();
    return new HelperProfile(
        helper.getId(),
        profile == null ? "Helper" : profile.getDisplayNickname(),
        eligible.stream().map(Qualification::getQualificationCode).distinct().toList(),
        eligible.stream().anyMatch(Qualification::acceptsMinorCallers),
        identity[4],
        identity[5],
        qualificationList(helper.getId()));
  }

  private QualificationList qualificationList(UUID helperId) {
    return new QualificationList(
        qualifications.findAllByHelperId(helperId).stream()
            .map(
                qualification ->
                    new QualificationItem(
                        qualification.getQualificationCode(),
                        qualification.isActive(),
                        qualification.isPartnerVerified(),
                        qualification.acceptsMinorCallers()))
            .toList());
  }

  private Account authorizedHelper(UUID helperId) {
    if (helperId == null) {
      throw new IllegalArgumentException("Helper ID is required");
    }
    Account helper = accounts.findById(helperId).orElseThrow(ProfileNotFoundException::new);
    if (!"HELPER".equals(helper.getRole())) {
      throw new ProfileNotFoundException();
    }
    verifyAffiliation(supervisorAccount(), helper);
    return helper;
  }

  private static void verifyAffiliation(Account supervisor, Account helper) {
    if (supervisor.getEntityCode() == null
        || !supervisor.getEntityCode().equals(helper.getEntityCode())) {
      throw new org.springframework.security.access.AccessDeniedException(
          "Helper belongs to a different partner organization");
    }
  }

  private Account supervisorAccount() {
    UUID id = requireSupervisor();
    return accounts.findById(id).orElseThrow(ProfileNotFoundException::new);
  }

  private static UUID requireSupervisor() {
    SecurityConfiguration.requireAnyAuthority("ROLE_SUPERVISOR");
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (principal.accountId() == null || !"ORDINARY".equals(principal.mode())) {
      throw new org.springframework.security.access.AccessDeniedException(
          "A registered Supervisor is required");
    }
    return principal.accountId();
  }

  private void notifyQualificationChange(UUID helperId, UUID supervisorId) {
    UUID eventId = UUID.randomUUID();
    notifications.deliver(
        helperId.toString(),
        eventId,
        NotificationResponse.Type.QUALIFICATION_UPDATE,
        helperId.toString());
    notifications.deliver(
        supervisorId.toString(),
        eventId,
        NotificationResponse.Type.QUALIFICATION_UPDATE,
        helperId.toString());
  }

  private static void validateQualificationCode(String code) {
    if (code == null || code.length() > 40 || !code.matches("[A-Za-z0-9_-]+")) {
      throw new IllegalArgumentException("Qualification code is invalid");
    }
  }

  private HelperAvailability response(UUID helperId, List<Availability> slots) {
    List<Qualification> eligible =
        qualifications.findAllByHelperId(helperId).stream()
            .filter(Qualification::isActive)
            .filter(Qualification::isPartnerVerified)
            .toList();
    return new HelperAvailability(
        slots.stream()
            .map(
                slot ->
                    new Slot(
                        slot.getDayOfWeek().name(),
                        slot.getStartTime().toString(),
                        slot.getEndTime().toString(),
                        slot.getTimeZone()))
            .toList(),
        eligible.stream().map(Qualification::getQualificationCode).distinct().toList(),
        eligible.stream().anyMatch(Qualification::acceptsMinorCallers));
  }

  private static UUID requireHelper() {
    SecurityConfiguration.requireAnyAuthority("ROLE_HELPER");
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (principal.accountId() == null || !"ORDINARY".equals(principal.mode())) {
      throw new org.springframework.security.access.AccessDeniedException(
          "A registered Helper is required");
    }
    return principal.accountId();
  }

  public record Slot(String dayOfWeek, String startTime, String endTime, String timeZone) {}

  public record EligibilityCriteria(
      String qualificationCode, boolean acceptsMinorCaller, Instant at) {}

  public record HelperAvailability(
      List<Slot> slots, List<String> themes, boolean acceptsMinorCallers) {}

  public record QualificationAssignment(String code, boolean active, boolean acceptsMinorCallers) {}

  public record QualificationItem(
      String code, boolean active, boolean partnerVerified, boolean acceptsMinorCallers) {}

  public record QualificationList(List<QualificationItem> items) {}

  public record QualificationVerificationOutcome(String qualificationCode, String status) {}

  public record HelperProfile(
      UUID helperId,
      String displayNickname,
      List<String> themes,
      boolean acceptsMinorCallers,
      String givenName,
      String familyName,
      QualificationList qualifications) {}

  public record HelperContact(
      UUID helperId,
      @com.fasterxml.jackson.annotation.JsonInclude(
              com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
          String phoneNumber) {}

  public static final class MissingPartnerCodeException extends RuntimeException {}

  public static final class ProviderUnavailableException extends RuntimeException {}

  private static final class ProfileNotFoundException extends RuntimeException {}
}
