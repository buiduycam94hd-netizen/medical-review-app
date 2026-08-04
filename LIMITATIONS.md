# Known Limitations

- The application is not a medical device and does not make treatment decisions.
- Quality Gate and provenance scores do not prove clinical correctness.
- Specialist review remains mandatory before clinical or educational use.
- OCR is not included in 1.0; scanned sources may contribute no text.
- Figure detection is not fully automatic; user confirmation is required.
- DOCX pagination may vary between Microsoft Word and LibreOffice.
- Job execution is local and not a distributed cloud queue.
- Protected LAN mode is intended for trusted networks, not public hosting.
- Identifiable patient records are outside the supported use case.

## Hierarchical synthesis v1.1

- Full chunk coverage means every extracted text chunk is processed within the
  configured safety cap; it does not guarantee every source statement becomes
  part of the final review.
- Evidence extraction and chapter writing remain model-generated and require
  expert review.
- Target word counts are not filled with unsupported text when sources are
  insufficient.
- Scanned pages without a text layer remain outside coverage until OCR is added.
- Rate limits depend on the user's Gemini project and model configuration.
