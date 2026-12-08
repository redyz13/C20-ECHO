package org.c20.echo.requests;

public final class AwaitingFeedbackRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "AWAITING_FEEDBACK";
  }

  @Override
  ListeningRequestState feedbackSubmitted() {
    return new TerminatedRequestState();
  }
}
