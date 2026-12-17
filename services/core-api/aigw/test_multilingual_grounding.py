from django.test import SimpleTestCase

from .grounding import check


class MultilingualGroundingTests(SimpleTestCase):
    def test_localized_percentages_and_decimal_separators(self):
        for answer in (
            "KAST was 62.4 percent.", "KAST 62,4 foiz.",
            "Ваш KAST 62,4 процента.", "KAST oranınız %62,4.", "KAST oranınız yüzde 62,4.",
            "Tu KAST fue del 62,4 por ciento.", "Seu KAST foi de 62,4 por cento.",
            "Dein KAST lag bei 62,4 Prozent.", "Votre KAST était de 62,4 pour cent.",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(check(answer, '{"ratio": 0.624}')["ungrounded"], [])
                self.assertEqual(check(answer, '{"kills": 62.4}')["ungrounded"], [
                    "62.4" if "62.4" in answer else "62,4",
                ])

    def test_percent_marks_do_not_leak_across_neighboring_numbers(self):
        evidence = '{"kast": 52, "kills": 7}'
        for answer in ("7 skor, %52 KAST", "7 skor %52 KAST", "KAST % 52, 7 skor", "52 % 7 skor", "52% 7 skor"):
            with self.subTest(answer=answer):
                self.assertEqual(check(answer, evidence)["ungrounded"], [])
        self.assertEqual(check("7% KAST, %52 skor", evidence)["ungrounded"], ["7"])
        self.assertEqual(check("52 skor", evidence)["ungrounded"], ["52"])
        self.assertEqual(check("The ratio was 0.52.", "KAST %52")["ungrounded"], [])

    def test_common_accusations(self):
        for answer in (
            "You were cheating.", "Siz aldov ishlatdingiz.", "Ты читер.",
            "Hile kullandın.", "Hiciste trampas.", "Você usou trapaça.",
            "Du hast gecheatet.", "Vous avez triche\u0301.",
        ):
            with self.subTest(answer=answer):
                self.assertTrue(check(answer, "")["accusation"])

    def test_accusations_with_localized_and_gaming_inflections(self):
        for answer in (
            "You were aimbotting.", "Siz chitdan foydalandingiz.", "Siz chitersiz.",
            "Du cheatest.", "Tu es une tricheuse.",
            "You were wallhacking.", "You are a wallhacker.", "Tu es un cheateur.", "Du hast gehackt.",
        ):
            with self.subTest(answer=answer):
                self.assertTrue(check(answer, "")["accusation"])

    def test_attached_ordinals_resolve_without_matching_game_and_weapon_names(self):
        for answer, number in (
            ("Tu as perdu le 19e round avec le MP9.", "19"),
            ("Revois le 23ème round de CS2.", "23"),
            ("Perdiste la 38ª ronda con la MP9.", "38"),
            ("Você perdeu o 19º round no CS2.", "19"),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(check(answer, "")["ungrounded"], [number])
                self.assertEqual(check(answer, f'{{"round": {number}}}')["ungrounded"], [])
        self.assertEqual(check("Vérifiez 19e2 ou le 19e round.", '{"round": 19}')["ungrounded"], ["19e2"])

    def test_ordinary_coaching_vocabulary_is_allowed(self):
        for answer in (
            "Use a cheat sheet for lineups and work on crosshair placement.",
            "Потренируйте наводку и чтение игры.", "Nişan almayı çalış.", "Evita las trampas del mapa.",
            "Faça a troca com seu parceiro.", "Übe die Platzierung des Fadenkreuzes.",
            "Gardez le viseur à hauteur de tête.",
        ):
            with self.subTest(answer=answer):
                self.assertFalse(check(answer, "")["accusation"])

    def test_exercises_only_exempt_the_count_at_that_position(self):
        for answer in (
            "2 drills, then 2 kills.", "2ta mashq va 2ta kill.", "2 упражнения и 2 раунда.",
            "2 kısa egzersiz ve 2 skor.", "2 ejercicios y 2 bajas.", "2 exercícios e 2 abates.",
            "2 Übungen und 2 Kills.", "2 exercices et 2 éliminations.",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(check(answer, "")["ungrounded"], ["2"])
        for answer in ("3 exercices", "%2 exercices", "−2 exercices", "2.2 exercices"):
            with self.subTest(answer=answer):
                self.assertEqual(len(check(answer, "")["ungrounded"]), 1)
