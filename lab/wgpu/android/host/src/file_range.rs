//! Read a seekable asset inside the APK without unpacking or reading adjacent assets.
use anyhow::{ensure, Context, Result};
use std::{
    fs::File,
    io::{self, Read, Seek, SeekFrom},
    os::{fd::FromRawFd, unix::fs::FileExt},
};

pub struct FileRange {
    file: File,
    start: u64,
    length: u64,
    position: u64,
}

impl FileRange {
    pub fn duplicate(fd: i32, start: u64, length: u64) -> Result<Self> {
        // The caller holds its descriptor open until this function returns.
        let raw = unsafe { libc::fcntl(fd, libc::F_DUPFD_CLOEXEC, 0) };
        if raw < 0 {
            return Err(io::Error::last_os_error()).context("duplicate scene asset descriptor");
        }
        // On success fcntl created a descriptor owned solely by the returned File.
        let file = unsafe { File::from_raw_fd(raw) };
        let end = start
            .checked_add(length)
            .context("scene asset range overflow")?;
        ensure!(
            end <= file.metadata()?.len(),
            "scene asset extends past its backing file"
        );
        Ok(Self {
            file,
            start,
            length,
            position: 0,
        })
    }
}

impl Read for FileRange {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let n = (buf.len() as u64).min(self.length - self.position) as usize;
        // pread uses a private offset even when the original descriptor shares a file cursor.
        let n = self
            .file
            .read_at(&mut buf[..n], self.start + self.position)?;
        self.position += n as u64;
        Ok(n)
    }
}

impl Seek for FileRange {
    fn seek(&mut self, to: SeekFrom) -> io::Result<u64> {
        let position = match to {
            SeekFrom::Start(n) => Some(n),
            SeekFrom::Current(n) => self.position.checked_add_signed(n),
            SeekFrom::End(n) => self.length.checked_add_signed(n),
        };
        self.position = position.filter(|&n| n <= self.length).ok_or_else(|| {
            io::Error::new(io::ErrorKind::InvalidInput, "seek outside scene asset")
        })?;
        Ok(self.position)
    }
}
