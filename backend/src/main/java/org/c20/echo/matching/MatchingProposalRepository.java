package org.c20.echo.matching;

import jakarta.persistence.LockModeType;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface MatchingProposalRepository extends JpaRepository<MatchingProposal, UUID> {
  @Lock(LockModeType.PESSIMISTIC_WRITE)
  @Query("select proposal from MatchingProposal proposal where proposal.id = :id")
  Optional<MatchingProposal> findForUpdate(@Param("id") UUID id);

  Optional<MatchingProposal> findByRequestIdAndHelperId(UUID requestId, UUID helperId);

  boolean existsByRequestIdAndHelperId(UUID requestId, UUID helperId);

  List<MatchingProposal> findAllByRequestIdAndStatus(UUID requestId, String status);

  @Query(
      """
      select proposal from MatchingProposal proposal
      where proposal.helperId = :helperId
        and proposal.status = 'PENDING'
        and proposal.expiresAt > :now
      order by proposal.createdAt, proposal.id
      """)
  List<MatchingProposal> findPendingForHelper(
      @Param("helperId") UUID helperId, @Param("now") Instant now);

  @Query(
      """
      select proposal from MatchingProposal proposal
      where proposal.status = 'PENDING'
        and proposal.expiresAt <= :now
      order by proposal.expiresAt, proposal.id
      """)
  List<MatchingProposal> findExpired(@Param("now") Instant now);
}
