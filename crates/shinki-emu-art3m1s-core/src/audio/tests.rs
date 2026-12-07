use super::*;

#[test]
fn full_queue_keeps_audio_commands_in_order() {
    let (tx, rx) = std::sync::mpsc::sync_channel(1);
    assert!(tx.try_send(MixerCommand::Suspend(true)).is_ok());
    let (_, finished_rx) = std::sync::mpsc::sync_channel(1);
    let audio = AudioBridge {
        tx,
        finished_rx,
        error: Arc::new(Mutex::new(None)),
        cancelled: Arc::new(AtomicBool::new(false)),
        handle: None,
    };
    std::thread::scope(|scope| {
        let sender = scope.spawn(move || {
            assert!(
                audio
                    .send(MixerCommand::Suspend(false))
                    .unwrap()
                    .is_continue()
            );
        });
        std::thread::sleep(Duration::from_millis(20));
        assert!(matches!(
            rx.recv_timeout(Duration::from_secs(1)),
            Ok(MixerCommand::Suspend(true))
        ));
        assert!(matches!(
            rx.recv_timeout(Duration::from_secs(1)),
            Ok(MixerCommand::Suspend(false))
        ));
        sender.join().unwrap();
    });
}

#[test]
fn disconnected_queue_is_only_cancellation_when_requested() {
    let (tx, rx) = std::sync::mpsc::sync_channel(1);
    drop(rx);
    let (_, finished_rx) = std::sync::mpsc::sync_channel(1);
    let audio = AudioBridge {
        tx,
        finished_rx,
        error: Arc::new(Mutex::new(None)),
        cancelled: Arc::new(AtomicBool::new(false)),
        handle: None,
    };
    assert_eq!(
        audio
            .send(MixerCommand::StopAll { fade_ms: 0 })
            .unwrap_err()
            .code,
        "SHINKI_EMU_ARTEMIS_AUDIO_QUEUE"
    );
    audio.cancelled.store(true, Ordering::Release);
    assert!(audio
        .send(MixerCommand::StopAll { fade_ms: 0 })
        .unwrap()
        .is_break());
    audio.close().unwrap();
}
