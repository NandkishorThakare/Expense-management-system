import re
from urllib.parse import urlparse

from django.contrib.auth import authenticate, get_user_model
from django.core import mail
from django.test import TestCase, override_settings


User = get_user_model()


class AccountProfileTests(TestCase):
    def test_profile_has_a_visible_sign_out_action(self):
        user = User.objects.create_user(
            username="member",
            password="Strong-Password-932!",
        )
        self.client.force_login(user)

        response = self.client.get("/expenses/profile/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Finished for now?")
        self.assertContains(response, 'action="/accounts/logout/"')
        self.assertContains(response, ">Sign out</button>")

    def test_profile_updates_only_the_signed_in_user(self):
        user = User.objects.create_user(
            username="member",
            password="Strong-Password-932!",
            email="member@example.com",
        )
        other_user = User.objects.create_user(
            username="other",
            password="Strong-Password-932!",
            email="other@example.com",
        )
        self.client.force_login(user)

        response = self.client.post(
            "/expenses/profile/",
            {
                "first_name": "Asha",
                "last_name": "Patel",
                "email": "asha@example.com",
            },
            follow=True,
        )

        self.assertRedirects(response, "/expenses/profile/")
        self.assertContains(response, "Profile saved. Your updated details are shown below.")
        self.assertContains(response, "asha@example.com")
        user.refresh_from_db()
        other_user.refresh_from_db()
        self.assertEqual(user.first_name, "Asha")
        self.assertEqual(user.email, "asha@example.com")
        self.assertEqual(other_user.email, "other@example.com")

    def test_signed_in_user_can_change_password(self):
        user = User.objects.create_user(
            username="member",
            password="Old-Password-932!",
        )
        self.client.force_login(user)

        response = self.client.post(
            "/accounts/password/change/",
            {
                "old_password": "Old-Password-932!",
                "new_password1": "New-Strong-Pass-550!",
                "new_password2": "New-Strong-Pass-550!",
            },
        )

        self.assertRedirects(response, "/expenses/profile/")
        self.assertIsNotNone(
            authenticate(username="member", password="New-Strong-Pass-550!")
        )

    def test_password_change_page_uses_spendly_account_template(self):
        user = User.objects.create_user(
            username="member",
            password="Old-Password-932!",
        )
        self.client.force_login(user)

        response = self.client.get("/accounts/password/change/")

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "accounts/password_change_form.html")
        self.assertContains(response, "<title>Change password — Spendly</title>")
        self.assertNotContains(response, "/static/admin/")
        self.assertNotContains(response, "Django administration")

    def test_login_rejects_external_next_redirect(self):
        User.objects.create_user(
            username="member",
            password="Strong-Password-932!",
        )

        response = self.client.post(
            "/accounts/",
            {
                "auth_action": "login",
                "username": "member",
                "password": "Strong-Password-932!",
                "next": "https://attacker.example",
            },
        )

        self.assertRedirects(response, "/expenses/")


class PasswordResetTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_user_can_reset_password_from_email_link(self):
        User.objects.create_user(
            username="member",
            password="Old-Password-932!",
            email="member@example.com",
        )

        response = self.client.post(
            "/accounts/password/reset/",
            {"email": "member@example.com"},
        )
        self.assertRedirects(response, "/accounts/password/reset/done/")
        self.assertEqual(len(mail.outbox), 1)

        reset_url = re.search(
            r"https?://testserver(?P<path>/accounts/password/reset/\S+)",
            mail.outbox[0].body,
        )
        self.assertIsNotNone(reset_url)
        reset_path = urlparse(reset_url.group(0)).path
        response = self.client.get(reset_path)
        self.assertEqual(response.status_code, 302)
        reset_path = response["Location"]
        response = self.client.get(reset_path)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["validlink"])

        response = self.client.post(
            reset_path,
            {
                "new_password1": "New-Strong-Pass-550!",
                "new_password2": "New-Strong-Pass-550!",
            },
        )
        self.assertRedirects(response, "/accounts/password/reset/complete/")
        self.assertIsNotNone(
            authenticate(username="member", password="New-Strong-Pass-550!")
        )
