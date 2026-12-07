package org.c20.echo.helpers;

import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface QualificationRepository extends JpaRepository<Qualification, UUID> {
  List<Qualification> findAllByHelperId(UUID helperId);

  List<Qualification> findAllByHelperIdAndActiveTrue(UUID helperId);

  List<Qualification> findAllByActiveTrueAndPartnerVerifiedTrueAndQualificationCode(
      String qualificationCode);

  Optional<Qualification> findByHelperIdAndQualificationCode(UUID helperId, String code);

  void deleteAllByHelperId(UUID helperId);
}
