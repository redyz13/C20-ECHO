package org.c20.echo.matching;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import org.c20.echo.communication.ListeningSessionRepository;
import org.c20.echo.helpers.Availability;
import org.c20.echo.helpers.AvailabilityRepository;
import org.c20.echo.helpers.Qualification;
import org.c20.echo.helpers.QualificationRepository;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
public class DatabaseEligibleParticipantProvider implements EligibleParticipantProvider {
  private final QualificationRepository qualifications;
  private final AvailabilityRepository availability;
  private final ListeningSessionRepository sessions;
  private final Clock clock;

  public DatabaseEligibleParticipantProvider(
      QualificationRepository qualifications,
      AvailabilityRepository availability,
      ListeningSessionRepository sessions,
      Clock clock) {
    this.qualifications = qualifications;
    this.availability = availability;
    this.sessions = sessions;
    this.clock = clock;
  }

  @Override
  @Transactional(readOnly = true)
  public CompletionStage<List<EligibleParticipant>> findEligible(EligibilityCriteria criteria) {
    if (criteria == null
        || criteria.categoryIds() == null
        || criteria.categoryIds().isEmpty()
        || criteria.at() == null) {
      return CompletableFuture.failedFuture(
          new IllegalArgumentException("Eligibility criteria are required"));
    }
    Instant at = criteria.at();
    Set<UUID> qualifiedHelpers = new HashSet<>();
    for (String categoryId : criteria.categoryIds()) {
      qualifications
          .findAllByActiveTrueAndPartnerVerifiedTrueAndQualificationCode(categoryId)
          .stream()
          .filter(
              qualification ->
                  !criteria.acceptsMinorCaller() || qualification.acceptsMinorCallers())
          .map(Qualification::getHelperId)
          .forEach(qualifiedHelpers::add);
    }
    if (qualifiedHelpers.isEmpty()) {
      return CompletableFuture.completedFuture(List.of());
    }
    Set<UUID> busyHelpers =
        new HashSet<>(sessions.findActiveHelperIds(new ArrayList<>(qualifiedHelpers)));
    Set<UUID> availableHelpers = new HashSet<>();
    for (Availability slot : availability.findAllByHelperIdIn(new ArrayList<>(qualifiedHelpers))) {
      var local = at.atZone(ZoneId.of(slot.getTimeZone()));
      LocalTime localTime = local.toLocalTime();
      if (slot.getDayOfWeek() == local.getDayOfWeek()
          && !localTime.isBefore(slot.getStartTime())
          && localTime.isBefore(slot.getEndTime())) {
        availableHelpers.add(slot.getHelperId());
      }
    }
    List<EligibleParticipant> eligible =
        availableHelpers.stream()
            .filter(helperId -> !busyHelpers.contains(helperId))
            .sorted()
            .map(helperId -> new EligibleParticipant(helperId.toString()))
            .toList();
    return CompletableFuture.completedFuture(eligible);
  }
}
