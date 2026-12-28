from rest_framework import serializers


class VerifizierungBestaetigenSerializer(serializers.Serializer):
    token = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=False,
    )


class VerifizierungErneutAnfordernSerializer(serializers.Serializer):
    email = serializers.EmailField(required=True)