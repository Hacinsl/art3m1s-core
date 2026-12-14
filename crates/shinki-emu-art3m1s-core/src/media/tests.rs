use super::*;
#[test]
fn rejects_video_without_fabricating_completion() {
    let events = HostEvents::new();
    events.set_enabled(true);
    events.push_media("video_play", "{}");
    assert!(
        drain(
            &events,
            &HostResources::new(),
            &mut WindowRequests::default()
        )
        .is_err()
    );
    events.set_enabled(false);
}
#[test]
fn missing_audio_source_plays_silence_to_keep_completion() {
    let directory = tempfile::tempdir().unwrap();
    let resources = HostResources::new();
    resources.mount_directory(directory.path()).unwrap();
    let commands = parse_media(
        br#"{"kind":"audio_se_play","payload":{"id":"boot","file":"sound/sysse/none.ogg"}}"#,
        &resources,
    )
    .unwrap();
    assert!(matches!(
        &commands[..],
        [MixerCommand::Play {
            sources: SourcePair {
                base: BaseSource::Silent,
                loop_file: None,
            },
            ..
        }]
    ));
}
#[test]
fn missing_loop_file_keeps_the_play_without_a_loop_point() {
    let directory = tempfile::tempdir().unwrap();
    std::fs::write(directory.path().join("intro.ogg"), b"intro").unwrap();
    let resources = HostResources::new();
    resources.mount_directory(directory.path()).unwrap();
    let commands = parse_media(
        br#"{"kind":"audio_bgm_play","payload":{
            "file":"intro.ogg","loop_file":"missing-loop.ogg","loop":true
        }}"#,
        &resources,
    )
    .unwrap();
    assert!(matches!(
        &commands[..],
        [MixerCommand::Play {
            sources: SourcePair {
                loop_file: None,
                ..
            },
            ..
        }]
    ));
}
#[test]
fn invalid_audio_commands_are_still_rejected() {
    for payload in [
        r#"{"kind":"audio_set_volume","payload":{"channel":"unknown","value":1}}"#,
        r#"{"kind":"audio_bgm_pan","payload":{"pan":"bad"}}"#,
    ] {
        assert!(parse_media(payload.as_bytes(), &HostResources::new()).is_err());
    }
}
#[test]
fn bgm_crossfade_uses_the_same_duration_for_both_voices() {
    let directory = tempfile::tempdir().unwrap();
    std::fs::write(directory.path().join("intro.ogg"), b"intro").unwrap();
    std::fs::write(directory.path().join("loop.ogg"), b"loop").unwrap();
    let resources = HostResources::new();
    resources.mount_directory(directory.path()).unwrap();
    let commands = parse_media(
        br#"{"kind":"audio_bgm_crossfade","payload":{
            "file":"intro.ogg","loop_file":"loop.ogg","loop":true,"time_ms":1200
        }}"#,
        &resources,
    )
    .unwrap();
    assert!(matches!(
        &commands[..],
        [MixerCommand::Play {
            channel: Channel::Bgm,
            id: None,
            sources: SourcePair {
                loop_file: Some(_),
                ..
            },
            loop_play: true,
            fade_ms: 1200,
            replace_fade_ms: 1200,
            ..
        }]
    ));
}

#[test]
fn script_gain_and_pan_use_native_thousandths() {
    assert_eq!(compat_gain(Some(1)), 0.001);
    assert_eq!(compat_gain(Some(1000)), 1.0);
    assert_eq!(compat_pan(Some(-1)), -0.001);
}
#[test]
fn native_caption_uses_the_host_window_title_contract() {
    let command = parse_ui(br#"{"kind":"caption","payload":{"data":"Native game"}}"#).unwrap();
    assert!(matches!(command, WindowCommand::Title(title) if title == "Native game"));
    assert!(parse_ui(br#"{"kind":"caption","payload":{"data":"bad\ncaption"}}"#).is_err());
    assert!(parse_ui(br#"{"kind":"caption","payload":{"data":42}}"#).is_err());
}
#[test]
fn unsupported_native_ui_still_fails_with_the_request_kind() {
    let error = parse_ui(br#"{"kind":"openbrowser","payload":{}}"#).unwrap_err();
    assert_eq!(error.code, "SHINKI_EMU_ARTEMIS_UI_UNSUPPORTED");
    assert!(error.to_string().contains("openbrowser"));
}
#[test]
fn native_dialog_carries_core_payload_to_the_host_modal() {
    let command = parse_ui(
        br#"{"kind":"dialog_show","payload":{"title":"Quit","message":"Leave?","hasCancel":true,"textfield":false,"textfieldSize":null,"initialText":""}}"#,
    )
    .unwrap();
    let WindowCommand::Dialog(dialog) = command else {
        panic!("expected dialog, got {command:?}");
    };
    assert_eq!(
        dialog,
        Dialog {
            title: "Quit".into(),
            message: "Leave?".into(),
            cancel: true,
            input: None,
        }
    );
    let command = parse_ui(
        br#"{"kind":"dialog_show","payload":{"title":"Name","message":"Input","hasCancel":false,"textfield":true,"textfieldSize":10,"initialText":"Alice"}}"#,
    )
    .unwrap();
    assert!(matches!(
        command,
        WindowCommand::Dialog(Dialog { cancel: false, input: Some(text), .. }) if text == "Alice"
    ));
    assert!(parse_ui(br#"{"kind":"dialog_show","payload":{}}"#).is_err());
}

#[test]
fn native_mouse_preserves_nulls_and_pending_caption() {
    let mut pending = WindowRequests::default();
    pending
        .push(parse_ui(br#"{"kind":"caption","payload":{"data":"Native game"}}"#).unwrap())
        .unwrap();
    pending
        .push(
            parse_ui(
                br#"{"kind":"mouse","payload":{"left":12,"top":null,"hide":1,"autohide":1000}}"#,
            )
            .unwrap(),
        )
        .unwrap();
    pending
        .push(
            parse_ui(
                br#"{"kind":"mouse","payload":{"left":null,"top":34,"hide":null,"autohide":0}}"#,
            )
            .unwrap(),
        )
        .unwrap();
    assert!(matches!(pending.take(), Some(WindowCommand::Title(_))));
    assert!(matches!(
        pending.take(),
        Some(WindowCommand::Pointer {
            x: Some(12),
            y: None,
            visible: None,
            autohide_ms: Some(1000)
        })
    ));
    assert!(matches!(
        pending.take(),
        Some(WindowCommand::Pointer {
            x: None,
            y: Some(34),
            visible: None,
            autohide_ms: Some(0)
        })
    ));
    assert!(pending.take().is_none());
    assert!(parse_ui(br#"{"kind":"mouse","payload":{"hide":"bad"}}"#).is_err());
}

#[test]
fn native_mouse_treats_nonzero_hide_as_idle_policy() {
    for (payload, expected_visible, expected_autohide) in [
        (r#"{"hide":0}"#, Some(true), None),
        (r#"{"hide":0,"autohide":1000}"#, Some(true), Some(1000)),
        (r#"{"hide":1}"#, None, Some(1000)),
        (r#"{"hide":1,"autohide":0}"#, None, Some(1000)),
        (r#"{"hide":1,"autohide":5000}"#, None, Some(5000)),
        (r#"{"hide":-1}"#, None, Some(1000)),
        (r#"{"autohide":1000}"#, None, Some(1000)),
        (r#"{"autohide":0}"#, None, Some(0)),
        (r#"{"hide":null,"autohide":null}"#, None, None),
    ] {
        let bytes = format!(r#"{{"kind":"mouse","payload":{payload}}}"#);
        let WindowCommand::Pointer {
            x,
            y,
            visible,
            autohide_ms,
        } = parse_ui(bytes.as_bytes()).unwrap()
        else {
            panic!("mouse configuration must remain a pointer command");
        };
        assert_eq!((x, y), (None, None));
        assert_eq!(visible, expected_visible, "payload {payload}");
        assert_eq!(autohide_ms, expected_autohide, "payload {payload}");
    }
}

#[test]
fn native_video_audio_keeps_an_open_source_after_temporary_cleanup() {
    let temporary = tempfile::tempdir().unwrap();
    let path = temporary.path().join("video.wav");
    std::fs::write(&path, b"native audio").unwrap();
    let payload = serde_json::json!({
        "kind": "video_audio_play",
        "payload": { "id": null, "path": path, "loop": true },
    });
    let commands = parse_media(
        &serde_json::to_vec(&payload).unwrap(),
        &HostResources::new(),
    )
    .unwrap();
    let MixerCommand::Play {
        id,
        channel,
        sources,
        loop_play,
        ..
    } = &commands[0]
    else {
        panic!("native video audio must enter the mixer");
    };
    assert!(id.is_none());
    assert_eq!(*channel, Channel::Video);
    assert!(*loop_play);
    assert!(!path.exists());
    let BaseSource::Media(base) = &sources.base else {
        panic!("video audio must keep its source open");
    };
    let mut bytes = [0; 5];
    assert_eq!(base.read_at(7, &mut bytes).unwrap(), 5);
    assert_eq!(&bytes, b"audio");
    let stop = parse_media(
        br#"{"kind":"video_audio_stop","payload":{"id":null}}"#,
        &HostResources::new(),
    )
    .unwrap();
    assert!(matches!(&stop[0], MixerCommand::StopVideo { id: None }));
    let all = parse_media(
        br#"{"kind":"video_stop_all","payload":{}}"#,
        &HostResources::new(),
    )
    .unwrap();
    assert!(matches!(all[0], MixerCommand::StopVideoAll));
}
