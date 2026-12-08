package org.c20.echo.requests;

public final class TerminatedRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "COMPLETED";
  }
}
