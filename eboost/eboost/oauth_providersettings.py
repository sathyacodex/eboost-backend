from allauth.socialaccount.providers.auth0.views import Auth0OAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.registration.views import SocialLoginView
import CONSTANTS


class Auth0Login(SocialLoginView):
    """Cognito extended class where callbacks can be specified. Refer below for example"""

    # https://dj-rest-auth.readthedocs.io/en/latest/installation.html#github

    adapter_class = Auth0OAuth2Adapter

    # Below should be the React app callback url
    callback_url = CONSTANTS.OAUTH_CALLBACK_URL
    client_class = OAuth2Client
