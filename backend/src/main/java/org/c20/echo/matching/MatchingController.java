package org.c20.echo.matching;

import java.util.List;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/matching/proposals")
public class MatchingController {
  private final MatchingService service;

  public MatchingController(MatchingService service) {
    this.service = service;
  }

  @GetMapping
  public List<MatchingService.ProposalView> list() {
    return service.listForCurrentHelper();
  }

  @PostMapping("/{proposalId}/acceptance")
  public MatchingService.ProposalDecision accept(@PathVariable UUID proposalId) {
    return service.accept(proposalId);
  }

  @PostMapping("/{proposalId}/rejection")
  public ResponseEntity<Void> reject(@PathVariable UUID proposalId) {
    service.reject(proposalId);
    return ResponseEntity.noContent().build();
  }
}
