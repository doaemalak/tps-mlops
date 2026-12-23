// Test de l'ecran (etat 1 : saisie) : les champs sont pre-remplis avec le dossier de Mme Benali.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:app_fraude/main.dart';

void main() {
  testWidgets('ecran de saisie pre-rempli', (WidgetTester tester) async {
    await tester.pumpWidget(const MaterialApp(home: EcranVerification()));
    expect(find.text('Controle de fraude'), findsOneWidget);
    expect(find.text('1800'), findsOneWidget);
    expect(find.text('Verifier'), findsOneWidget);
  });
}
