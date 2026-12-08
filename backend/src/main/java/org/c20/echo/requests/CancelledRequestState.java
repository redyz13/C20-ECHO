package org.c20.echo.requests;

public final class CancelledRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "CANCELLED";
  }
}
