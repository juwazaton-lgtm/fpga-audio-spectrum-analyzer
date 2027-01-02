onerror {quit -code 1}
vcd file i2s_rx.vcd
vcd add /tb_i2s_rx/bclk /tb_i2s_rx/rst_n /tb_i2s_rx/ws /tb_i2s_rx/sd
vcd add /tb_i2s_rx/dut/pcm_data /tb_i2s_rx/dut/sample_valid
run -all
vcd flush
quit -f
