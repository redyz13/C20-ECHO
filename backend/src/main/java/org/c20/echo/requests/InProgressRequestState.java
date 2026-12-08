package org.c20.echo.requests;

public final class InProgressRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "IN_PROGRESS";
  }

  @Override
  ListeningRequestState sessionEnded(boolean sapCaller) {
    return sapCaller ? new TerminatedRequestState() : new AwaitingFeedbackRequestState();
  }
}
