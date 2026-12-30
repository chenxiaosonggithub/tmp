ssh_cmd="ssh -t chenxiaosong@172.21.20.210"
script_dir=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
source "$script_dir/../common-ssh.sh"

case "$1" in
1)
	session="tianyi"
	if tmux has-session -t $session 2>/dev/null; then
		tmux att -t $session;
	else
		tmux new -t $session;
	fi
	;;
2)
	do_tmux ai vm $2
	;;
3)
	do_tmux code non_root_docker
	;;
4)
	do_tmux build non_root_docker
	;;
5)
	do_tmux qemu01
	;;
6)
	do_tmux qemu02
	;;
7)
	do_tmux qemu03
	;;
8)
	do_tmux qemu04
	;;
9)
	do_tmux qemu05
	;;
*)
	do_tmux "$@"
	;;
esac
