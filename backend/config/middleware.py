from django.middleware.csrf import CsrfViewMiddleware


def protected_view():
    pass


class LocalApiCsrfMiddleware(CsrfViewMiddleware):
    def process_view(self, request, callback, callback_args, callback_kwargs):
        view = protected_view if request.path.startswith("/api/") else callback
        return super().process_view(request, view, callback_args, callback_kwargs)
