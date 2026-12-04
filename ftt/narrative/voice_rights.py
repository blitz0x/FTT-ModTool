"""Shared responsible-use notices; user attestations are not legal verification."""
OPTIONAL = ('Voice cloning is optional, installed only on request. You can build, '
            'record dialogue, playtest and publish mods without AI voice support.')
RIGHTS = ('Use only reference recordings you have the right to use for voice cloning, '
          'and obtain the speaker’s explicit consent or other valid authorization. '
          'Owning a recording, game or copy of a sound does not grant permission to clone a voice or redistribute the result.')
SHARING = ('Do not publish, upload, sell or share cloned voices or sounds unless you have '
           'all necessary permissions for that use and distribution, including applicable recording, performance and voice rights. '
           'Unauthorized distribution can violate copyright, personality/publicity rights, contracts or other laws and is not responsible use. '
           'Free mods and private sharing are not automatic exceptions. Clearly disclose AI-generated audio to recipients.')
PROJECT_SHARING = ('Generated recordings are embedded in project files and may be included in exported mods. '
                   'Do not share project files or mod packages containing audio you are not authorized to distribute.')
ATTEST = ('I confirm I have permission for this use and will not distribute any audio without the necessary rights.')


def review_audio(world, parent, ask):
    """Conservatively review all custom dialogue audio, including unmarked legacy clones.

    No permission state is persisted. Ordinary project saving is unaffected.
    """
    from ftt.narrative.dialogue_voice import has_audio
    if not has_audio(world):
        return True
    return bool(ask('Audio rights and responsible use',
                    'This build may include custom recordings or cloned audio.\n\n'
                    + RIGHTS + '\n\n' + SHARING + '\n\n' + PROJECT_SHARING
                    + '\n\nFor local testing, confirm you have permission for the intended local use. '
                    'For distribution, confirm you have the necessary distribution rights. '
                    'FTT cannot verify these permissions.\n\n' + ATTEST + '\nContinue with this build?',
                    parent=parent))
