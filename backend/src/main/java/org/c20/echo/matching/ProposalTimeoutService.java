package org.c20.echo.matching;

import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

@Service
public class ProposalTimeoutService {
  private final MatchingService matching;

  public ProposalTimeoutService(MatchingService matching) {
    this.matching = matching;
  }

  @Scheduled(
      fixedDelayString = "${echo.matching.timeout-scan-delay:1000}",
      initialDelayString = "${echo.matching.timeout-scan-initial-delay:10000}")
  public void processDueTransitions() {
    matching.expireDueWork();
  }
}
