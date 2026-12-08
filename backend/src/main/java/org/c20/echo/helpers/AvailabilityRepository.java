package org.c20.echo.helpers;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AvailabilityRepository extends JpaRepository<Availability, UUID> {
  List<Availability> findAllByHelperIdOrderByDayOfWeekAscStartTimeAsc(UUID helperId);

  List<Availability> findAllByHelperIdIn(List<UUID> helperIds);

  void deleteAllByHelperId(UUID helperId);
}
