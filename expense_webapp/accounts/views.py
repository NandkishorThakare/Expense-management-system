from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import UpdateView

from expenses.models import Expense

from .forms import ProfileForm, SignUpForm


class AccountAccessView(View):
    template_name = "registration/login.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("home")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return self.render_page(request)

    def post(self, request):
        active_panel = "signup" if request.POST.get("auth_action") == "signup" else "login"
        login_form = AuthenticationForm(request)
        signup_form = SignUpForm()

        if active_panel == "signup":
            signup_form = SignUpForm(request.POST)
            if signup_form.is_valid():
                User = get_user_model()
                with transaction.atomic():
                    is_first_account = not User.objects.filter(
                        is_staff=False,
                        is_superuser=False,
                    ).exists()
                    user = signup_form.save()
                    if is_first_account:
                        Expense.objects.filter(owner__isnull=True).update(owner=user)
                login(request, user)
                return redirect(self.get_safe_redirect(request))
        else:
            login_form = AuthenticationForm(request, data=request.POST)
            if login_form.is_valid():
                login(request, login_form.get_user())
                return redirect(self.get_safe_redirect(request))

        return self.render_page(
            request,
            login_form=login_form,
            signup_form=signup_form,
            active_panel=active_panel,
        )

    @staticmethod
    def get_safe_redirect(request):
        redirect_to = request.POST.get("next") or request.GET.get("next", "")
        if redirect_to and url_has_allowed_host_and_scheme(
            url=redirect_to,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect_to
        return settings.LOGIN_REDIRECT_URL

    def render_page(
        self,
        request,
        login_form=None,
        signup_form=None,
        active_panel="login",
    ):
        return render(
            request,
            self.template_name,
            {
                "login_form": login_form or AuthenticationForm(request),
                "signup_form": signup_form or SignUpForm(),
                "active_panel": active_panel,
                "next": request.POST.get("next", request.GET.get("next", "")),
                "demo_mode": settings.SPENDLY_DEMO_MODE,
            },
        )


class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "expenses/profile.html"
    success_url = reverse_lazy("profile")
    extra_context = {"active_nav": "profile"}

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(
            self.request,
            "Profile saved. Your updated details are shown below.",
        )
        return super().form_valid(form)
